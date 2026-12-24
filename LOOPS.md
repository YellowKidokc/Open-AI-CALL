# Universal controller

Open **CONTROLLER.bat** or enter **controller** in LOOPS.bat. Read [the controller guide](Controller/README.md) for research queues, failure repair and external programs. Auto can also select **deep-research** and **develop-page**.

# Start here

Extract the ZIP into a short, writable path such as `C:\Tools\LoopHub`. Keep the hub and any companion repositories together in that folder. Use Python 3.11 or 3.12 with Tk, Node.js 22.13+ and Git for Windows.

1. In the AI-Loop project folder, double-click **SETUP_LOOPS.bat** once. It installs the Markdown parser, HTML and CSS tools, Playwright and Chromium in a dedicated environment or browser cache.
2. To connect other projects run **CONNECT_TOOLS.bat**. Choose individually. Git downloads can be large. Existing folders with valid entry points are reused. No automatic pull or deletion occurs.
3. Open **LOOPS.bat**. Type **publish-preview** to try Markdown and CSS locally without keys. Press Enter at the prompt and paste a path to a Markdown file or folder. Leave the second path empty or give a stylesheet. Pick a style.
4. Look in **DP/Outbox**. Each run gets a new folder. Source files stay untouched. View the generated HTML and check the JSON reports before sharing it.

For automatic selection press Enter at the loop menu. Example prompt:

> Prepare a mobile-friendly FTP preview of "C:\Papers\Draft.md" with "C:\Styles\reading.css"

You can also paste locations separately. Use double quotes inside prompts. Folders contribute immediate files for the page and research tools. Snapshot scans the folder tree. Use dedicated folders without private keys. Do not open untrusted HTML in a normal browser.

## What DeepSeek can select

The editable routing instructions are in `Backside/loops/director.md`. Auto sends the displayed prompt, file names and inventory after confirmation. The model plans one to three known routes, each with a style. Research, page and forecast steps can be combined. Drafts pass forward to page steps only. It cannot issue shell commands. The program starts that route. A route needing paid requests or an external program asks first. Without files, a writing request can generate a Markdown draft for another call. Manual HTML and CSS use the input files and style setting directly. They do not rewrite prose from a free-text prompt.

| Type this | What happens |
|---|---|
| html | Stages a copy, adds a missing title or blank production footer, builds the FTP shell and checks the article, local media and unresolved template slots. |
| css | Tests an existing HTML document or a rendered Markdown page. Pick original, compact or reading and optionally provide a CSS file. |
| publish-preview | Runs both steps on Markdown. This never publishes. |
| brief | Compares supplied sources, requires evidence from two when available and reports limitations. |
| audit | Challenges individual claims and records supported, contradicted or inconclusive verdicts. |
| basis | Launches the actual SEEKER CLI with the question. Follow its research checkpoints in the terminal. |
| mastra | Starts Mastra Studio. Open researchWorkflow, start a run, enter the question and review findings. Stop the local server with Ctrl+C. |
| forecast | Every connected prediction engine guesses the next event from the Prediction_GUI history. Guesses are logged there as open predictions. Works offline. |
| prediction | Opens Prediction_GUI. Import events, run shadow predictions, then record the actual outcome in the GUI. |
| binary | Uses OpenRouter to compare two typed candidates or two files. Enter a specific question and avoid identifying either author. |
| pipeline | Opens the pipeline Action Center. Choose and confirm the operation there. |
| snapshot | Select one folder, then classic, forge or views. Views generates Snapshot, Keywords, Graphic, Obsidian, Matrix and Academia plus an index. |
| dp or oai | Opens the original batch menu with its own inbox, numbered formats and parallel controls. See README.md. |

### What the checks mean

The preview uses the supplied production template, design registry, sentence layer and media contract in Backside. The footer format is in `Backside/production_preview/PRODUCTION.md`. Use local media under the document folder. Keep alternative text on images. Review markers and unchecked approvals stay open. Titles and ordinary Markdown work without a footer. The original template may fetch fonts and icons when you open it.

CSS checks run in Chromium at 375, 768 and 1366 pixels with external requests blocked. Existing HTML is measured with scripts disabled. Use static pages with local images and CSS. External fonts, dynamic apps, remote images, nested CSS imports and media playback need manual review. Up to two automatic overflow repairs follow the initial measurement. Inspect changes.css and layout.json. Each page is independent.

Brief and audit accept UTF-8 Markdown, text, JSON or CSV, up to 60,000 characters combined. Optionally search Crossref with separate public terms. It returns abstracts when available. Offline, skip that prompt and supply local files. The analysis itself still requires DeepSeek. Each draft must quote the indexed source text verbatim and pass a second model review. Up to three attempts and six calls. No final report on failed validation. Keep sources.json and pass files private. Matching a quotation does not prove the conclusion.

Binary makes two independent requests with fresh random labels and opposite presentation order. Invalid votes and disagreements require review. Labels reduce position bias but cannot guarantee impartiality. comparison.json records both candidates and mappings locally. The choice is advisory and never resolves the prediction ledger.

### Keys and companion projects

Set provider keys in the environment only. Never paste secrets into a prompt.

| Feature | Configuration |
|---|---|
| Routing, writing, brief, audit | DEEPSEEK_API_KEY. Default deepseek-v4-flash |
| Binary | OPENROUTER_API_KEY. Default openai/gpt-4.1-nano. Check current provider pricing |
| Original OpenAI hub | OPENAI_API_KEY |
| SEEKER | Follow basis_research_agents/README.md for Anthropic or Ollama and any desired research sources |
| Mastra Studio | Set EXA_API_KEY and OPENAI_API_KEY for the default model setup. External research tools control their own billing and limits |

The connector uses pinned Git revisions in Backside/loops/resources.py for new installations. Prediction_GUI and pipeline-workflows stay independent. The catalog lists discovered engines and packet launchers, which can still need optional dependencies. The workflow repository at 02c7d373 lacks the engines.pipeline.pof_bridge import required by SYSTEM.bat. Use the separate Action Center or the direct Snapshot integration. Check each external action before confirming, especially actions that move files, send data or publish.

### Command line

From the project folder with the environment activated:

```
python -m Backside.loops --loop publish-preview --style original --prompt "" "paper.md"
python -m Backside.loops --loop snapshot --version views --prompt "" "documents"
python -m Backside.loops --loop binary --prompt "Which forecast best fits the observations?" "one.txt" "two.txt"
python -m unittest discover -v
```

For Linux or macOS install the dependencies with `python3 -m pip install -r Backside/loops/requirements.txt` in a virtual environment, then `python3 -m playwright install chromium`. Connect companions with `python3 -m Backside.loops.resources`. Windows-only pipeline actions need Windows.
