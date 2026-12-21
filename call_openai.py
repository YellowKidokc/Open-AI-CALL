#!/usr/bin/env python3
"""
OpenAI Direct-Call Script
=========================
Reads your prompt from  prompt.txt,
attaches every file from  input/,
sends it all to the OpenAI API,
prints the response AND saves it to  output/,
and shows an estimated cost breakdown.

Usage:
    python call_openai.py            (uses defaults from config.txt)
    python call_openai.py --dry-run  (show what WOULD be sent, no API call)
"""

import os
from Controller import team
import sys
import json
import glob
import time
import pathlib
import argparse
import datetime
import mimetypes

# ---------------------------------------------------------------------------
#  Pricing table  (USD per 1 000 tokens as of 2025-Q2 — update when needed)
# ---------------------------------------------------------------------------
PRICING = {
    # model name          : (input $/1K, output $/1K)
    "gpt-4o":              (0.0025,  0.0100),
    "gpt-4o-mini":         (0.00015, 0.0006),
    "gpt-4-turbo":         (0.0100,  0.0300),
    "o1":                  (0.0150,  0.0600),
    "o3-mini":             (0.0011,  0.0044),
}

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
CONFIG_PATH = SCRIPT_DIR / "config.txt"
PROMPT_PATH = SCRIPT_DIR / "prompt.txt"
INPUT_DIR = SCRIPT_DIR / "input"
OUTPUT_DIR = SCRIPT_DIR / "output"

# File extensions we know how to read as text
TEXT_EXTENSIONS = {
    ".txt", ".md", ".csv", ".json", ".xml", ".html", ".htm",
    ".py", ".js", ".ts", ".c", ".cpp", ".h", ".java", ".rb",
    ".rs", ".go", ".sh", ".bat", ".ps1", ".yaml", ".yml",
    ".toml", ".ini", ".cfg", ".conf", ".log", ".sql", ".r",
    ".tex", ".bib", ".rst", ".org", ".slack", ".eml",
}

# Image extensions the vision models accept
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


# ---------------------------------------------------------------------------
#  Helpers
# ---------------------------------------------------------------------------

def parse_config(path: pathlib.Path) -> dict:
    """Read KEY=VALUE pairs from config.txt, ignoring comments and blanks."""
    cfg = {}
    if not path.exists():
        return cfg
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, _, value = line.partition("=")
            if key.strip() in ('MODEL', 'MAX_TOKENS', 'TEMPERATURE'):
                cfg[key.strip()] = value.strip()
    return cfg


def read_prompt(path: pathlib.Path) -> str:
    """Read prompt.txt, stripping comment lines."""
    if not path.exists():
        sys.exit(f"ERROR: prompt file not found: {path}")
    lines = path.read_text(encoding="utf-8").splitlines()
    content_lines = [l for l in lines if not l.strip().startswith("#")]
    text = "\n".join(content_lines).strip()
    if not text:
        sys.exit("ERROR: prompt.txt is empty (only comments). Write your prompt there first.")
    return text


def gather_input_files(input_dir: pathlib.Path):
    """Return list of (relative_name, abs_path, kind) for every file in input/."""
    files = []
    if not input_dir.exists():
        return files
    for p in sorted(input_dir.rglob("*")):
        if (p.is_file() and not p.is_symlink() and p.name.lower() != 'config.txt'
                and not any(x.startswith('.') for x in p.relative_to(input_dir).parts)
                and p.suffix.lower() not in ('.pem', '.key', '.local')):
            ext = p.suffix.lower()
            if ext in IMAGE_EXTENSIONS:
                kind = "image"
            elif ext in TEXT_EXTENSIONS or is_likely_text(p):
                kind = "text"
            else:
                kind = "binary_skip"
            files.append((p.relative_to(input_dir), p, kind))
    return files


def is_likely_text(path: pathlib.Path) -> bool:
    """Best-effort check: try reading first 8 KB as UTF-8."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            f.read(8192)
        return True
    except (UnicodeDecodeError, PermissionError):
        return False


def estimate_tokens(text: str) -> int:
    """Rough token count: ~4 chars per token for English."""
    return max(1, len(text) // 4)


def format_cost(model: str, input_tokens: int, output_tokens: int) -> str:
    """Return a human-readable cost estimate."""
    if model not in PRICING:
        return f"(pricing data not available for model '{model}')"
    in_rate, out_rate = PRICING[model]
    in_cost = (input_tokens / 1000) * in_rate
    out_cost = (output_tokens / 1000) * out_rate
    total = in_cost + out_cost
    lines = [
        f"  Model          : {model}",
        f"  Input tokens   : ~{input_tokens:,}",
        f"  Output tokens  : ~{output_tokens:,}",
        f"  Input cost     : ${in_cost:.6f}",
        f"  Output cost    : ${out_cost:.6f}",
        f"  ESTIMATED TOTAL: ${total:.6f}",
    ]
    return "\n".join(lines)


import base64


def build_messages(prompt_text: str, files: list) -> list:
    """Build the messages array for the Chat Completions API."""
    # We put everything in a single user message.
    # Text files are inlined; images are sent as base64 image_url blocks.
    content_parts = []

    # 1. The user's prompt
    content_parts.append({"type": "text", "text": prompt_text})

    # 2. Attached files
    for rel_name, abs_path, kind in files:
        if kind == "text":
            file_text = abs_path.read_text(encoding="utf-8", errors="replace")
            header = f"\n--- FILE: {rel_name} ---\n"
            content_parts.append({"type": "text", "text": header + file_text})
        elif kind == "image":
            mime = mimetypes.guess_type(str(abs_path))[0] or "image/png"
            b64 = base64.b64encode(abs_path.read_bytes()).decode("ascii")
            content_parts.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{b64}"},
            })
        else:
            content_parts.append({
                "type": "text",
                "text": f"\n[Skipped binary file: {rel_name}]\n",
            })

    return [{"role": "user", "content": content_parts}]


def save_output(text: str, model: str) -> pathlib.Path:
    """Write the response to output/ with a timestamped filename."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = OUTPUT_DIR / f"response_{model}_{ts}.txt"
    out_path.write_text(text, encoding="utf-8")
    return out_path


# ---------------------------------------------------------------------------
#  Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Call the OpenAI API with your prompt + files.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would be sent without making the API call.")
    args = parser.parse_args()

    # --- Config ---
    cfg = parse_config(CONFIG_PATH)
    api_key = os.getenv("OPENAI_API_KEY", "")
    model = cfg.get("MODEL", "gpt-4o")
    max_tokens = int(cfg.get("MAX_TOKENS", "4096") or "0")
    temperature = float(cfg.get("TEMPERATURE", "0.7"))

    if not api_key or api_key.startswith("sk-PASTE"):
        if not args.dry_run:
            sys.exit(
                "ERROR: No valid API key found.\n"
                "Set OPENAI_API_KEY in the environment."
            )

    # --- Prompt ---
    prompt_text = read_prompt(PROMPT_PATH)

    # --- Input files ---
    files = gather_input_files(INPUT_DIR)

    print("=" * 60)
    print("  OpenAI Direct-Call")
    print("=" * 60)
    print(f"  Model       : {model}")
    print(f"  Temperature : {temperature}")
    print(f"  Max tokens  : {max_tokens or 'model default'}")
    print(f"  Prompt size : {len(prompt_text):,} chars")
    print(f"  Input files : {len(files)}")
    for rel, _, kind in files:
        tag = "IMG" if kind == "image" else ("TXT" if kind == "text" else "SKIP")
        print(f"    [{tag}] {rel}")
    print("=" * 60)

    # Build API messages
    messages = build_messages(prompt_text, files)

    # Estimate input tokens from the serialized payload
    title = files[0][1].stem if len(files) == 1 else prompt_text.splitlines()[0] if prompt_text else 'Direct call'
    with team.context(title=title, name='OpenAI direct'):
        preview = team.preamble('preview', 'Preview only')
    payload_text = json.dumps([{'role':'system','content':preview}, *messages])
    est_input_tokens = estimate_tokens(payload_text)

    # --- Dry run ---
    if args.dry_run:
        print("\n-- DRY RUN (no API call) --")
        print(f"\nEstimated input tokens: ~{est_input_tokens:,}")
        est_output = min(max_tokens or 4096, 4096)
        print(f"Assumed output tokens : ~{est_output:,}")
        print()
        print(format_cost(model, est_input_tokens, est_output))
        print("\nPrompt preview (first 500 chars):")
        print("-" * 40)
        print(preview, prompt_text[:500], sep="\n\n")
        print("-" * 40)
        return

    usage = {}
    t0 = time.time()
    with team.context(title=title, name='OpenAI direct'):
        reply = team.complete((api_key, 'https://api.openai.com/v1', model), messages,
                              max_tokens=max_tokens, temperature=temperature, usage_out=usage)
    elapsed = time.time() - t0

    # --- Output ---
    print(f"\nResponse received in {elapsed:.1f}s\n")
    print("=" * 60)
    print(reply)
    print("=" * 60)

    # Save to file
    out_path = save_output(reply, model)
    print(f"\nSaved to: {out_path}")

    # Cost breakdown
    in_tok = usage.get('prompt_tokens', est_input_tokens)
    out_tok = usage.get('completion_tokens', 0)
    print("\n--- Cost Estimate ---")
    print(format_cost(model, in_tok, out_tok))
    print()


if __name__ == "__main__":
    main()
