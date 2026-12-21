# AI Loop

Run research, turn Markdown into HTML, and connect command-line programs to a controller that checks each step. When a step fails, the controller looks for a verified local repair before requesting a new AI patch.

**Try the repair demo without an API key.** Open `CONTROLLER.bat`, choose `demo`, then repeat the demo to see the controller reuse its first repair. Open the generated `Review.html` for the evidence.

## Getting started

For multi-step jobs, start with **CONTROLLER.bat** and the [controller guide](Controller/README.md).

For the new DeepSeek front door, research, prediction and publishing loops, see [LOOPS.md](LOOPS.md).

Install Python 3.10 or newer with the Windows Python launcher or add Python to PATH.
The new hub uses the standard library. The original RUN.bat and DRY_RUN.bat still run the older single-request tool.

| Double-click | Drop files here | Replies go here | Key variable |
|---|---|---|---|
| OAI.bat | OAI/Inbox | OAI/Outbox | OPENAI_API_KEY |
| DP.bat | DP/Inbox | DP/Outbox | DEEPSEEK_API_KEY |

On Linux or macOS, run `python3 -m Backside.hub OAI` or `python3 -m Backside.hub DP` from this directory.

## Try it without spending anything

1. Put two UTF-8 text files in `DP/Inbox/Grouping/Trial/`.
2. Open DP.bat. Choose **1** for the default inbox. **2** lets you browse with `?` or paste both folder paths. **3** checks local settings, input readability and outbox access without contacting the provider.
3. Choose `1,2` to preview four calls. Each file gets its own request for each selected format.
4. Add up to five shared instructions. Press Enter or type `no` to stop. Enter any call number to review, skip, switch format or add up to five instructions specific to that call. Press Enter to finish editing.
5. Choose 1–30 parallel calls. Press Enter at the send question to cancel. Without a key the preview ends automatically.

## Change the output layout

Both launchers use `Backside/Props/`. Open a numbered folder.

- **prompt.txt** describes what to do with the file.
- **template.txt** contains the blank layout the model should fill. Edit just this file to change the layout. Leave it empty for free-form replies.

There are three examples. Copy a folder to `04`, `05`, and so on up to `20`. Use unique numbers. Select one, several or `all`. Within each batch the hub runs the selected numbers in ascending order. Each request receives the original file independently. The model fills the layout in the same request. Formatting is best effort.

## Queue order

| Order | Location | Behavior |
|---|---|---|
| 1 | Priority/ | Finish priority requests before any later batch |
| 2 | Series/ | One at a time in natural order, so 2 comes before 10 |
| 3 | Grouping/ | One subfolder at a time, files within it in parallel. Loose files here form a final group |
| 4 | Other folders | One folder at a time, including its nested files |
| 5 | Loose inbox files | Run last |

Folders sort before files at each level. Parallelism is per launcher and defaults to one. Series does not pass replies to the next file. Each run creates its own outbox directory, separated by format and source path. Files remain in the inbox. Move finished inputs before another run to avoid repeat charges.

Use a dedicated input folder. Supported files include UTF-8 text, Markdown, CSV, JSON and source code. OAI also accepts PNG, JPEG, GIF and WebP with a compatible model. PDFs and Office documents are skipped. Check the preview for sensitive content before sending.

## Live calls

Set the corresponding environment variable or create a private `Backside/OAI.local` or `Backside/DP.local` file. Use one key=value pair per line with the key variable from the table. Optionally add `MODEL=your-model-name`. Environment keys take precedence. OAI also accepts the original config.txt key and model. Defaults are gpt-4o and deepseek-v4-flash. Use a model available to your account.

Keep local key files private and outside input folders. Only y or yes at the final confirmation sends requests. HTTP 401 usually means a key problem. For 429, check quota and lower parallelism. Failed calls are reported individually and are never retried automatically. To retry selected files, use a separate input folder or skip completed calls.

Run the offline tests with `python3 -m unittest discover -v`.
