# AI Loop desktop

Extract the whole folder before launching. On Windows, use Python 3.11 or 3.12 with Tk. Double-click **AI_LOOP.bat**. On other platforms use `python -m Controller.gui` from the project folder. The repair demo needs only Python and Tk. For publishing, install Node.js 22.13+ and run **SETUP_LOOPS.bat** once, then reopen the desktop. On Linux or macOS install `Backside/loops/requirements.txt` and run `python -m playwright install chromium` in the same Python environment.

## First run

1. Leave **Local only** checked. Select **Repair demo** and click **Run**. Read the live log. Run the demo a second time to try the verified repair from the first run.
2. Select **Review & resume**, choose a run and open **Review report**. The report shows the checks, solution history, predictions and NLP opinion. **Working copy** opens the latest checkpoint, which may still need verification.
3. Try **Markdown → HTML + CSS** with one Markdown file and optional local media beside it. The controller builds a copy, checks the FTP page, and measures layout at 375, 768 and 1366 pixels. After a Markdown repair on a CSS failure it rebuilds the HTML before checking again. Original files are left alone. A passed layout does not clear the editorial checklist.
4. Use **Answer** and **Submit** at the bottom for interactive questions. Read the log before agreeing to commands, charges or changes. Blank answers use the displayed default. **Stop** interrupts the worker. Check external effects before resuming.

## Working with loops

- **Research or prompt queue** takes one question and one or more source files or folders. For a batch, leave the task blank and put one question per .md or .txt file in **Prompt queue**. Jobs run in natural order. Local mode indexes evidence. For synthesis, turn Local only off, set the DeepSeek key and confirm the request. Crossref is optional and sends search terms online.
- **DeepSeek auto** routes to a loop after confirmation. **DP** and **OAI** use the guided inbox, numbered templates and 1–30 workers. Leave task and sources blank for those inboxes. **binary** compares two files via OpenRouter. See [loop instructions](LOOPS.md).
- **Programs** opens Controller/Programs. Drop in a trusted JSON definition following example.json and click **Refresh**. The director sees registered names. It cannot supply shell commands. Read the displayed command arrays before accepting. A local program still has ordinary system access, including networking. Local only blocks built-in provider requests and Crossref in the desktop. External projects launched via CONNECT_TOOLS have their own provider and budget settings.
- **Review & resume** handles controller jobs. Approve or reject completed work, enter feedback and resume, or use More evidence for research. Add new sources on New job first. A paused run can resume from its checkpoint. An identical step result three times pauses before another routing call. A resume grants another set of limits. Raw batch replies and one-shot previews are in provider outboxes.
- **Scoreboard** counts passed checks, correct pass forecasts, attempted repair replays, built-in provider requests and estimated charges. A failed check followed by a successful repair counts as two checks. Unpriced calls are unknown, even when the cost column reads zero. Prediction_GUI is optional. The built-in baseline and text checks work without it.
- Verified repairs are shared among runs under Controller/Runs. For two trusted program definitions to share a repair, set the same nonempty top-level `repair_family` string in both and use identical step definitions. The failure, filename and input fingerprint must match, and the check must run again. Keep this directory private and trusted.

## Team message and spending

Supply OPENAI_API_KEY, DEEPSEEK_API_KEY or OPENROUTER_API_KEY through the environment before opening the app. Do not put secrets in files, prompts or feedback. Remove old file-based keys. The desktop never asks for a key. Inspect sources before sending them.

Each built-in model request starts with the team message. The private package uses Controller/Private/team.md. The public fallback Controller/team.md is a generic example. Set TEAM_PREAMBLE to the full path of the standards Markdown file to use its fenced message directly. The runner uses the first team block. If you set a path, it must be readable.

Paper ID and title are optional. For repeated work on one paper, use the same ID each time. Leave both blank for a queue of distinct papers. Defaults derive from the file stem or task. A filled-in ID applies to the entire launch. CLI equivalents are PAPER_ID and PAPER_TITLE. Each call gets a unique ID. Method rotation is recorded in reservation order across sessions in Controller/Private/ledger.sqlite3. Keeping this file preserves rotation and cost history.

**Paper reviews** shows recent requests. Controller/Private/Reviews/<call ID>/ holds reply.md, WHAT CHANGES THE PAPER.md, Open floor.md and metadata.json. A missing section is left empty and flagged. Structured tasks request a JSON envelope so the router, developer and blind vote can read the exact result separately. All notes stay private on disk. The named preamble is sent to the selected provider with each request.

**Calls total** defaults to 24 across one desktop launch, including queues. The controller allows at most 100 per job. Adjust the total for large queues. **Budget $** at zero disables the dollar limit. To enable it enter a budget and the highest applicable input or output price per million tokens across all models used. The app reserves based on serialized bytes, framing allowance and maximum output. It replaces the reservation with reported cost or a token estimate when available. Failed or interrupted calls may retain reservations. Estimates cannot guarantee a provider invoice. Use provider-side limits too. CLI variables are LOOP_CALL_CAP, LOOP_BUDGET_USD, LOOP_USD_PER_MILLION. Separate launches and independent third-party tools do not share these caps.
