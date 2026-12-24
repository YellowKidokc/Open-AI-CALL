# Universal loop controller

Open **CONTROLLER.bat** from the folder above this one. Python 3.11 or newer is recommended. Try **demo** first. A deliberately malformed JSON file stops the conversion. A registered repair script fixes a copy. The controller reruns conversion, checks the result, then sends the verified copy to a word counter. The original remains broken on purpose. No API key is needed.

## Run twelve research questions

1. Drop one question per UTF-8 text or Markdown file in **Prompts**. Number them 01 through 12 for predictable order. Each is a separate job. To run a single question, type it at the research prompt.
2. Drop sources into **Sources** or enter a file or folder when prompted. The same source collection serves all questions. The controller searches subfolders. Use a dedicated collection without credentials, customer data or other material you cannot share.
3. Choose **research**. Local-only mode builds the index and link list. For analysis, choose **no** at the local-only question. Set DEEPSEEK_API_KEY in your environment first.
4. Leave the question blank to run the queue. Leave the folder blank for Sources. Online discovery is optional. Crossref receives search terms derived from the question and follow-up guidance when enabled. Leave that off for private questions.
5. Check the call ceiling before confirming. The default is at most 10 passes and 24 model requests per question per invocation. The normal intake, screen, draft and challenge sequence takes seven requests with decisions. A 12-question queue runs sequentially. Starting a fresh queue runs every prompt again.
6. Open **Runs/queue-….html** for a batch, or the run's **Review.html**. Check both papers, exact quotations, objections and limitations. Keep this folder private. The reports and logs can contain source text.
7. Open **CONTROLLER.bat** again, choose **review**, and enter the run name. Choose **more** to add evidence and explain what the AI missed. **resume** continues a paused step or reruns the last step. **approve** closes a reviewed run locally. **reject** records that the problem remains unsolved. No automatic publication occurs.

The screen ranks up to 100 distinct texts by query overlap. It sends selected excerpts to DeepSeek for a shortlist of up to eight. Two distinct source texts are required across the pair. The controller verifies quotation text and citation IDs. Abstracts are labeled. It does not fetch arbitrary links, infer the truth of a quotation, or guarantee that sources are independent. Links without text are leads only. The skeptical reviewer is another pass with the same model. If the controller stops before review it marks the job incomplete.

Supported local inputs include TXT, Markdown, CSV, JSON, text-based PDF and HTML. Scanned PDF files need OCR elsewhere. In the full hub run SETUP_LOOPS.bat for PDF, HTML and browser dependencies. The standalone version can add document readers with `python -m pip install pypdf beautifulsoup4`.

## HTML developer loop in the full hub

Choose **page** and select a Markdown document. The controller uses the FTP shell from the supplied template, preserves the review checklist, and runs CSS checks at three widths. Source assets must remain beside the original. A trailing comma in the production JSON can be repaired locally. Other errors may produce a DeepSeek patch proposal. Inspect the diff before allowing a retry. The page adapter is available in the full hub only.

## Register another program

Copy Programs/example.json to a new name in Programs. Choose **program**, pick the definition, then select a working folder. Each step runs a trusted command in a fresh copy. Place inputs and scripts in that folder. For example, these steps can be two entirely different programs.

```json
{
  "start": "build",
  "steps": {
    "build": {
      "description": "Build a draft from the files in this copy",
      "run": ["{python}", "build.py", "{request}"],
      "check": ["{python}", "check.py"],
      "editable": ["build.py"],
      "next": ["build", "review"]
    },
    "review": {
      "description": "Grade the draft and print remaining problems",
      "run": ["{python}", "review.py"],
      "next": ["build", "review"]
    }
  }
}
```

Supply your own scripts for this example. A program must have a command-line entry point or a wrapper. Desktop-only apps need an adapter. The controller cannot infer the state of arbitrary windows.

- Use an array of arguments. No shell expansion. Use absolute executable paths or commands on PATH. The working directory is the pass copy. Save outputs there for the next step. Print a concise result for DeepSeek.
- **{python}** means the current interpreter. **{work}** means the copy. **{request}** points to JSON with task, step, attempts and feedback. Read feedback as data. Never execute model output.
- Exit zero means success. A nonzero exit, a failing **check** or a 300-second command timeout starts repair. The program and its check are both rerun. A successful step can repeat only if its own name appears in **next**. An empty list stops. Local mode follows the first different allowed step.
- Use **repair** with an argument array such as `["{python}", "fix.py", "{failure}"]` for a trusted automatic repair. It receives an error record and starts from the pre-error copy. It takes precedence over AI suggestions. Otherwise **editable** lists files DeepSeek can propose changing one at a time with your explicit approval. Two repairs per consecutive failure sequence are allowed. For unresolved failures inspect failure.json, logs and the current copy before resuming.
- Copies are checkpoints, not operating-system sandboxes. External commands can change files elsewhere and contact services. Only use trusted definitions and trusted saved runs. Avoid commands with irreversible effects. Credentials matching common secret names are removed from child environments. Dependencies, Git metadata, symbolic links and local configuration may be excluded from copies. Use a dedicated working folder. Keep the run output outside that folder.
- Resume from the original run only once at a time. A saved pending director decision is retried without rerunning the completed program. A crash midway through a command can require manual verification before replay.

## Command line

Run from the directory containing Controller. The independent core uses the Python standard library. The command-line limits apply per invocation and per job.

```
python -m Controller demo
python -m Controller research --local --source "D:\Papers" --prompt "What would disprove this claim?"
python -m Controller research --queue Controller/Prompts --online --steps 10 --calls 18
python -m Controller program --program Controller/Programs/example.json --source Controller/Example --local --prompt "Check conversion"
python -m Controller --resume "Controller/Runs/RUN-NAME" --action more --source "D:\More papers" --prompt "Find contrary evidence"
```

## Prediction and repair history

Every controller pass gets a forecast before execution. After the step, **Review.html** shows the observed outcome, a guess about whether the reader would accept the result, and a local NLP opinion. The console shows the latest signals during the run. The director receives them when deciding whether to repeat, switch or stop. A prediction cannot skip a check or approve a result.

In the full hub, every loadable Prediction_GUI engine votes on comparable prior results, using Prediction_GUI's own Python environment. Engines without enough data abstain. A majority decides, and the ensemble is shown but not counted twice. If the engines cannot run, the frequency and recency baselines are used. The standalone package uses frequency alone when Prediction_GUI is absent. Before three examples, or without a majority, the display uses a rule and explicitly labels it. Before execution the initial rule expects success on a first attempt and failure after an error. After execution the initial guess depends on the required checks. A program without a separate check has little evidence even if it exits successfully. Passing a command, satisfying a reader and proving a claim are different outcomes.

The NLP opinion uses local phrase rules to flag unresolved or positive language in the reported result or error. The full hub also extracts keywords and statistics with Prediction_GUI. This opinion can misread context. It does not call another paid model or establish factual correctness.

Use **review → approve** or **review → reject** to supply reader feedback. Rejecting keeps the run open. Resume or ask for more research to continue. Only explicit decisions score the reader prediction. Requesting more material by itself does not count as rejection. Step outcomes score the execution forecast separately. Runs with the same output parent share local, per-step history in .opinions.sqlite3, separated by mode and program definition. Keep one trusted run active per run folder.

The controller appends UTC events to each run's **events.jsonl**. The separate pass folders contain opinion.json, failure or result records, proposals and command logs. Repair records identify the triggering failure, method, rationale, file changes, hashes and the subsequent recheck. Small modified UTF-8 files may include a bounded diff. A recheck confirms only what was tested. Logs can contain private text and paths. These records are local, editable files and cannot capture unreported side effects outside the working copies.

## Reuse a verified fix before requesting a new patch

Run **demo** twice with the same output folder. On the second run the console shows the prior run name, pass and fix. Open Review.html to see the earlier verification, the change and the new recheck.

When a program or FTP page step fails, the controller reads existing events.jsonl logs under the same Runs parent, including logs from the prediction release. It looks for the same step, program definition or page name, failure type and error message, ignoring generated working paths. It uses the latest eligible repair that passed its own rerun and matches the current file fingerprint. Only a single existing UTF-8 file up to 1 MB can be restored. The file must be an editable target, the input Markdown, or an eligible data file changed by a registered fixer. The controller checks the saved file against its recorded hash before copying it into a fresh working copy.

A replay gets one attempt. On failure the controller restores the previous input before using the normal repair process. Failed or operator-rejected replays retire their source repair. Incomplete records, rejected fixes, missing files and changed inputs are skipped. This lookup covers file repairs. It does not cache research answers, skip other AI steps, or override approvals for newly proposed patches.

Keep **Runs** private and trusted. The logs and retained repair copies together are the repair history. A person able to edit both could change them. Do not import run folders from strangers. To carry history forward when upgrading, keep the earlier Runs folder or use the same custom output directory.
