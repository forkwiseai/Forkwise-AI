export const DOC_GROUPS = [
  { title: "Start here", slugs: ["getting-started", "how-forkwise-decides", "finishing-projects", "choosing-a-model", "own-api-keys"] },
  { title: "Working with Forkwise", slugs: ["the-computer", "modes-and-checkpoints", "projects", "files-and-uploads", "voice"] },
  { title: "Make it yours", slugs: ["skills", "memory", "abilities", "connectors", "project-settings"] },
  { title: "Your computer and browser", slugs: ["desktop-app", "terminal", "chrome-extension"] },
  { title: "Accounts", slugs: ["github-and-gmail", "schedules-and-secrets"] },
  { title: "Developers", slugs: ["api", "api-events", "self-hosting"] },
]

export const DOCS = {
  "finishing-projects": {
    title: "How Forkwise finishes projects",
    summary: "Why you get a real, working project and not a single file demo.",
    body: `Forkwise is built to deliver complete projects. Here is what happens behind the scenes when you ask it to build something.

## It plans first

For anything bigger than a quick script it loads the matching skills (for example **fullstack-app** and **frontend-design**), then plans the user stories, every page, the data model, the API routes and the stack. The pages and features go on the task list you see on the right, so nothing is forgotten.

## It builds like a team

- A router with a pages folder, one file per page, shared components and an API layer on the front end.
- Separate routes, models, schemas, services and database setup on the back end, with settings from environment variables.
- A real database (SQLite unless you ask for another one), real sign up and sign in with hashed passwords, real API calls, uploads and live updates where they make sense.
- Loading, empty and error states on every page.

It builds in slices: one feature end to end, then it runs the build and fixes every error before the next.

## It checks its own work

Before Forkwise may finish, an automatic review looks at what actually happened in the run, not at what the model says:

- Items left on the task list.
- Very large single files that should be split.
- A user interface with only one or two files and no pages.
- An app that was built but never started and opened.
- A last command or build that failed.
- A bigger project without a README.

If anything is found, the agent gets the list and keeps working. You see a short notice, *Checking the work before finishing*, when this happens.

## It does not stop half way

If the model writes "now I will run the server" but does not actually do it, or ends a turn with no answer, Forkwise sends it back to work. If a model is busy or cannot be reached, the next model takes over. If a run still stops, the chat says why and you can send **continue**.

## Getting the best result

- Say who it is for, the pages and features you need, and the language of the site.
- Pick a strong model for big projects. Small free models make more mistakes on long tasks.
- Name the stack if you care about it. If you ask for something that does not fit together, such as "a C# backend with FastAPI", Forkwise picks the sensible reading and tells you.`,
  },
  "choosing-a-model": {
    title: "Choosing a model",
    summary: "Which model to pick for which job, and what happens when one is busy.",
    body: `Open the model picker next to the send button. Models are grouped by maker: Claude, OpenAI, Gemini, DeepSeek, Qwen, Llama, Mistral, Kimi, GLM and more. Use the tabs or type to search; your recent picks are at the top.

## Rules of thumb

| Job | Pick |
| --- | --- |
| Big projects, long builds, refactors | The strongest coding models you have, such as Claude Sonnet or Opus, GPT-5 class, or Qwen3 Coder |
| Quick questions and small scripts | A fast, small model |
| Research and long documents | A model with a large context window |
| Images in your message | A model marked *sees images* |

Free models are great for trying things, but on long agent tasks they make more mistakes, repeat themselves or stop early.

## Thinking level

Under the models you can set how long reasoning models think: Auto, Low, Medium or High. Higher is slower and uses more of your plan, but helps with hard bugs and planning.

## When a model is busy

If a model is rate limited, overloaded or cannot be reached, Forkwise switches to the next available model and tells you in a short notice. The busy model is rested for a few minutes.`,
  },
  skills: {
    title: "Skills",
    summary: "Expert playbooks the agent loads for a task, built in and your own.",
    body: `A skill is a step by step method for one kind of job, written the way a senior engineer works. Forkwise comes with 24 of them, and it can save new ones it learns.

## Using skills

- The agent loads a matching skill by itself when a task fits.
- Add one to your message with **+, Add a skill**, or type **/** in the message box and pick from the list.
- Up to five skills per message. They show as chips on your message.

## Built in skills

**Build:** fullstack-app, frontend-design, large-codebase, plan-big-feature, api-design, database, ai-features, mobile-app, seo-web.

**Quality:** debug-systematically, code-review, tdd, refactor-safely, security-audit, performance, e2e-testing.

**Ship:** git-workflow, deploy, upgrade-dependencies.

**Research:** web-research, data-analysis.

**Documents:** documents (Word, Excel, PowerPoint and PDF), write-docs.

**Browser:** browser-tasks.

## Your own skills

When the agent finds a good procedure it can save it with *save_skill*. You can also ask: "save this as a skill". See and turn off your skills under **Customize, Abilities**. In a project you can also keep skills as files in \`.forkwise/skills/NAME.md\`.`,
  },
  "chrome-extension": {
    title: "Forkwise for Chrome",
    summary: "Let the agent work in your own browser, signed in as you, only on the sites you allow.",
    body: `Some tasks need your accounts: a store admin, an analytics dashboard, a CMS. Forkwise for Chrome lets the agent open tabs in your own Chrome, Edge or Brave, where you are already signed in.

## Set it up

1. Install the [desktop app](/download) and sign in. The extension comes with it.
2. In the app open **Settings, Computer, Your own Chrome** and press **Set up**. It opens the extensions page and copies the extension folder path.
3. Turn on **Developer mode**, press **Load unpacked**, paste the path and choose the folder. The Forkwise button appears in the toolbar.

When it is connected, the app and the website show **Your own Chrome: connected**.

## How it behaves

- The agent works only in tabs of the purple **Forkwise** tab group. It cannot see your other tabs unless you press **Let Forkwise use this tab** in the toolbar popup.
- The first time it wants to use a site, a small window asks: **Allow this time**, **Always allow on this site** or **Don't allow**. Manage always allowed sites in the popup.
- While it controls a tab, Chrome shows a bar that says the tab is being controlled. Press **Cancel** on it, or **Stop now** in the popup, to stop at once. **Pause** blocks everything until you resume.
- It never types passwords, card numbers or one time codes itself, and never buys, sends or deletes without your clear yes.

The desktop app must be open while the extension is in use.`,
  },
  api: {
    title: "API and API keys",
    summary: "Drive Forkwise from your own code: chats, tasks and live events.",
    body: `Everything you do in chats can be done from code with an API key. The base address is \`https://api.forkwiseai.com\`.

## Create a key

Open **Settings, API keys**, give the key a name and press **Create key**. Copy it right away; it is shown only once. Send it in every request:

\`\`\`
Authorization: Bearer fwk_...
\`\`\`

A key can use chats, projects and runs. It cannot read or change your password, email, billing, account settings or other keys. Revoke a key at any time; programs using it stop at once. Usage counts against your plan.

## Start a chat

\`\`\`bash
curl https://api.forkwiseai.com/api/chats \\
  -H "Authorization: Bearer $FORKWISE_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"model": "", "mode": "auto"}'
\`\`\`

The answer has \`chat.id\`. Optional fields: \`project_id\`, \`model\` (a key from \`GET /api/auth/me\` models), \`mode\` (\`auto\`, \`ask\` or \`plan\`).

## Give it a task

\`\`\`bash
curl https://api.forkwiseai.com/api/chats/CHAT_ID/messages \\
  -H "Authorization: Bearer $FORKWISE_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"content": "Build a REST API for a todo app with tests", "skills": ["fullstack-app"]}'
\`\`\`

The answer has \`run_id\`. If a run is already working in that chat, the message is queued and \`queued\` is true.

## Other endpoints

| Method and path | What it does |
| --- | --- |
| GET /api/chats | List your chats |
| GET /api/chats/ID | A chat with all its messages and the last run |
| DELETE /api/chats/ID | Delete a chat |
| GET /api/runs/ID/events | Live events of a run (see [Events](/docs/api-events)) |
| POST /api/runs/ID/stop | Stop a run |
| POST /api/runs/ID/respond | Answer a question or an approval: \`{"id": "CALL_ID", "value": "allow"}\`. For approvals send allow, always or deny; for questions send the answer text |
| GET /api/projects | List projects |
| GET /api/skills | Your skills and the built in ones |

## Errors and limits

Errors come back as JSON with \`detail\`. 401 means a missing or revoked key, 403 an action keys may not do, 404 something that is not yours or does not exist, and 429 that your plan's usage for today is used up.`,
  },
  "api-events": {
    title: "API: live events",
    summary: "Stream every step of a run as server sent events.",
    body: `\`GET /api/runs/RUN_ID/events\` streams a run as server sent events. Each event is a line \`data: {...}\` with JSON. Lines that start with \`:\` keep the connection open; ignore them. If you reconnect, pass \`?after=N\` with the last \`seq\` you saw plus one.

## Event types

| type | Meaning | Fields |
| --- | --- | --- |
| step | A new model turn starts | step |
| text | Answer text as it streams | text |
| reasoning | Thinking text, for models that show it | text |
| tool_start | A tool call begins | id, name, args |
| tool_output | Live output of a running command | id, text |
| tool_end | A tool call finished | id, ok, text |
| assistant | A finished model turn | content, tool_calls |
| todos | The task list changed | todos |
| waiting | The agent needs an answer or an approval | id, kind (approval or question), name, args or the question |
| answered | A waiting call was answered | id, value |
| file | The agent shared a result file | path |
| preview | A live preview started | port, url |
| notice | A short message for the user | text |
| error | The run failed | text |
| done | The run ended | status: done, stopped or error |

## Example in Python

\`\`\`python
import json, os, requests

head = {"Authorization": "Bearer " + os.environ["FORKWISE_KEY"]}
url = "https://api.forkwiseai.com/api/runs/" + run_id + "/events"
with requests.get(url, headers=head, stream=True) as events:
    for line in events.iter_lines():
        if not line.startswith(b"data: "):
            continue
        event = json.loads(line[6:])
        if event["type"] == "text":
            print(event["text"], end="", flush=True)
        if event["type"] == "done":
            break
\`\`\`

When the stream ends, read the whole chat with \`GET /api/chats/CHAT_ID\` for the final messages and files changed.`,
  },
  "github-and-gmail": {
    title: "GitHub and Gmail",
    summary: "Link one or more GitHub and Google accounts and let Forkwise use them.",
    body: `Open **Settings, Connected accounts**.

## GitHub

Press **Sign in with GitHub**, or paste a personal access token. You can link several accounts, give each a label such as Work, and rename or remove them later. Tokens are encrypted on the server and never shown again or given to the model. Clone and push use them for you.

With a GitHub account linked, ask things like "clone my private repo acme/site, fix the failing test and open a pull request". Pushing, opening pull requests and issues, and commenting ask for your approval every time.

## Gmail, Drive and Calendar

Choose the services you want, then press **Link a Google account**. Link a second account the same way. Forkwise can search and read mail, save drafts, look through Drive and handle calendar events, but only for the services you allowed. **Sending an email always asks first.**

## If something fails

If an account shows **Reconnect**, its access was revoked or expired. Remove it and link it again. Google sign-in only works when the server owner has added Google client keys; GitHub tokens work everywhere.`,
  },
  "schedules-and-secrets": {
    title: "Schedules and secrets",
    summary: "Run tasks on a timer and store API keys safely.",
    body: `## Schedules

Open **Settings, Schedules** and press **New schedule**. Write what Forkwise should do, choose hourly, daily, weekdays or weekly, and the time in your time zone. Each run becomes a normal chat you can open later. Use **Run now** to test it.

Scheduled runs happen while you are away, so they never wait for approval. They use only the tools that need no approval and skip anything that does, then say so in their report. You can have up to 20 schedules, and runs count against your daily usage.

## Secrets

Open **Settings, Secrets** and save a value under a name like \`STRIPE_KEY\`. Forkwise passes secrets to its terminal and to commands as environment variables, so a command can read \`$STRIPE_KEY\`. Values are encrypted, cannot be read back, and are not written into files, chats or logs. A secret can apply to every project or to one.`,
  },
  "terminal": {
    title: "Forkwise in your terminal",
    summary: "Run the agent in any folder from your shell: it edits files and runs commands right there.",
    body: `The Forkwise terminal app works in the folder you start it in. It reads and edits your files, runs commands and shows every step as it goes, like the desktop app but inside your shell.

## Install

You need [Node.js](https://nodejs.org) 18 or newer. Then run this once in any terminal (PowerShell, Terminal, bash or zsh):

\`\`\`
npm install -g https://github.com/hoomanyyy/forkwise-releases/releases/download/current/forkwise-cli.tgz
\`\`\`

Run the same command again later to update.

## Sign in

\`\`\`
cd my-project
forkwise
\`\`\`

The first run shows a code like \`ABCD-1234\` and opens forkwiseai.com in your browser. Check that the code matches and press **Approve**. The terminal is now signed in to your account and appears under **Settings, API keys** as "Terminal on" plus your computer's name. Remove it there, or run \`forkwise logout\`, to sign it out.

## Use

Type what you want and press Enter, for example \`add a contact page with a form that emails me\`.

- **Esc** stops the agent. **Ctrl+C** twice quits.
- When the agent wants to run something that needs your approval, answer **y** (allow), **a** (always) or **n** (deny).
- Conversations are kept per folder. They also appear in your chats on forkwiseai.com, so you can continue on another device.

| Command | What it does |
|---|---|
| /help | List the commands |
| /new | Start a new conversation |
| /mode agent, plan or ask | How independently it works (see [Modes](/docs/modes-and-checkpoints)) |
| /model | Pick a model |
| /web | Open this conversation on forkwiseai.com |
| /status | Show the account, folder and model |
| /clear | Clear the screen |
| /logout | Sign this computer out |

## From scripts

\`\`\`
forkwise "fix the failing tests"     # start with a first message
forkwise -p "update the changelog"   # run one task, print the result and exit
forkwise --plan                      # start in plan mode
forkwise -C ../other-project         # work in another folder
forkwise --new                       # start a new conversation
\`\`\`

## Safety

The agent can only touch the folder you started it in and its subfolders. Use \`--ask\` or \`/mode ask\` to make it ask before every change and command. Your sign-in is stored in \`~/.forkwise/cli.json\`, readable only by your user.`,
  },
  "desktop-app": {
    title: "The desktop app",
    summary: "Chat with the agent about your folders, and open a full editor when you want to see the code.",
    body: `Forkwise Desktop runs on Windows, macOS and Linux and has two views:

- **Agents** (the default): your chats on the left, grouped by the folder they work in, and the conversation in the middle. Start a chat by choosing a folder and **This PC** or **Cloud** above the message box.
- **IDE**: a file explorer, Monaco tabs, real terminals and the agent on the right. Press **IDE** in the title bar or **Ctrl Alt E** to switch.

## Install and sign in

Download the app from the [Download page](/download), install it and sign in. The app links your computer to your account by itself; you never paste a token. The installers are not code signed yet, so Windows SmartScreen or macOS may ask you to confirm the first run.

## This PC or Cloud

The picker above the message box decides where a new chat runs:

- **This PC**: the agent reads, edits and runs the folder you chose, in your own shell. Pick a recent folder, or open another with **Ctrl O**.
- **Cloud**: the same window works on a cloud workspace, exactly like the web app. Your computer does not need to stay on.

The line above the message box always shows where a chat runs. You can also talk with the agent: the round button in an empty message box starts a voice conversation.

## Modes

Choose a mode in the composer, or press **Shift Tab** to cycle:

- **Agent** works on its own and shows every step.
- **Plan** writes a plan first and builds after you approve it.
- **Ask first** asks before it changes a file or runs a command. It is the safest choice for your own files.

## The editor

- **Ctrl P** opens any file, **Ctrl Shift P** opens the command palette and **Ctrl Shift F** searches in every file.
- Files the agent changed are marked in the explorer, and each step in the chat opens the file it touched.
- **Ctrl** plus the backtick key shows the terminal; add **Shift** to open another one. Terminals are real shells: PowerShell, cmd, Git Bash or WSL on Windows, zsh or bash elsewhere.
- **Ctrl B** hides the side bar and **Ctrl Alt B** hides the agent. All shortcuts are in **Settings, Shortcuts**.

## Staying in control

- The agent only works in the folder you opened.
- **Settings, This computer, Pause the agent here** stops any chat from acting on this computer until you resume.
- Press **Ctrl+Alt+Shift+X** (Cmd on macOS) anywhere to stop everything at once.
- Keep your project in git; changes on your computer have no automatic undo.`,
  },

  "getting-started": {
    title: "Getting started",
    summary: "Create an account, send your first message and see Forkwise work.",
    body: `Forkwise is a chat assistant with its own computer. This page takes you from a new account to your first finished project.

## Create your account

Open [Start free](/register), enter your name, email and a password. The first screen you see is the new chat page.

## Send your first message

Type anything in the box and press Enter. Try one of these to see the three kinds of work:

- \`Hi!\` gets a short, normal answer.
- \`What is the US dollar rate today?\` makes Forkwise search the web and answer with sources.
- \`Build a landing page for a coffee shop and show it to me\` turns on the computer and builds a real site.

## Watch it work

When Forkwise uses its computer, each step appears in the chat as a small line: a file it wrote, a command it ran, a page it opened. Click a line to see the details, such as the code change or the command output.

The task list and progress show in the right panel next to the chat. When it starts a website, the **Preview** panel opens on the right.

## Keep talking

Ask for changes in plain words: "make the header darker", "add a contact form", "use Persian for all text". You can send a message while it is working; it reads it at the next step.

## Next steps

- Learn [how Forkwise decides](/docs/how-forkwise-decides) what each message needs.
- Explore [the computer](/docs/the-computer) panel.
- Choose a [mode](/docs/modes-and-checkpoints) for how independently it works.`,
  },
  "how-forkwise-decides": {
    title: "How Forkwise decides",
    summary: "Why \"hello\" gets an answer and \"build a site\" gets a site.",
    body: `Forkwise reads every message and picks the kind of work it needs. You never have to switch modes or open a project first.

## Four kinds of requests

| You say | Forkwise does |
|---|---|
| A greeting, thanks or small talk | Answers in text. No files, no computer. |
| A question it can answer from knowledge | Explains it directly. |
| Anything about the current world: prices, rates, news, versions | Searches the web, reads the best sources, answers with numbers and links. |
| Make, change, run or analyse something | Uses its computer until the job is done and checked. |

## Remembering

"Remember that my company is called RHINOREL" saves a fact to [memory](/docs/memory). Forkwise never writes such facts into files.

## Finishing the job

For real work, Forkwise keeps going until the result is built, running and verified. It writes a task list, runs what it builds, opens sites in a real browser and fixes errors. It only asks you when a decision truly belongs to you, such as a brand name.

> Tip: if Forkwise misunderstood, just say so. "No, I only wanted the answer, not a file" works.`,
  },
  "the-computer": {
    title: "The computer",
    summary: "Preview, Files, Changes and Terminal in the panel next to the chat.",
    body: `Every chat has a private Linux computer with Python, Node.js, git, ffmpeg, ImageMagick and a real Chromium browser. Open the panel with the button in the top right of a chat.

## Preview

Web apps that Forkwise starts appear here while it works. Switch between desktop, tablet and phone widths, reload, or open the preview in a new tab.

## Files

Browse every file in the project. Click a file to open it in a full code editor, change it and press **Save** or Ctrl+S. Download single files or the whole project as a zip.

## Changes

See exactly what changed during the last task, file by file, with added and removed lines.

## Terminal

A real shell on the same computer. Run commands, check logs and see background jobs such as running servers, which you can stop with one click.

## What the computer can do

- Install packages with pip and npm.
- Reach the internet to download data and call APIs.
- Run servers and keep them running in the background.
- Take screenshots of pages and read console errors.

The computer goes to sleep after a while without use. Your files stay; Forkwise restarts servers when needed.`,
  },
  "modes-and-checkpoints": {
    title: "Modes and checkpoints",
    summary: "Choose how much Forkwise does alone, and undo anything.",
    body: `Pick a mode from the menu under the message box, or press Shift+Tab to switch.

## Auto

Forkwise works from start to finish on its own and checks its result. Best for most tasks.

## Ask first

Before Forkwise changes a file or runs a command, it shows what it wants to do and waits. Choose **Allow**, **Allow for this chat**, or **Deny** with a note about what to do instead.

## Plan

Forkwise only reads, searches and researches, then writes a complete plan. Review it and press **Approve and build** to switch to Auto and start, or **Keep planning** to change it.

## Checkpoints

Every message you send is a checkpoint. Hover over one of your messages and press the history button to go back to it. Later messages are removed, the files return to how they were, and your message comes back to the box so you can change it.

## Slash commands

| Command | What it does |
|---|---|
| \`/plan\`, \`/auto\`, \`/ask\` | Switch the mode |
| \`/init\` | Write a FORKWISE.md file with notes about the project |
| \`/compact\` | Summarize the chat to free up space |
| \`/new\` | Start a new chat |
| \`/memory\` | Open your memories |
| \`/abilities\` | Open tools and skills |`,
  },
  projects: {
    title: "Projects",
    summary: "Group chats that share files, instructions and memories.",
    body: `A project is a folder of work with its own files, instructions and memories. Every chat in the project uses the same computer folder, so a new chat can continue where the last one stopped.

## Create a project

Open **Projects** in the sidebar and press **New project**. Give it a name and a short description.

## Instructions

Write instructions that apply to every chat in the project, such as brand colors, the stack, or the tone of the copy. Forkwise reads them before every answer.

## FORKWISE.md

For bigger projects, Forkwise keeps a file called \`FORKWISE.md\` in the project folder with what the project is, how to run it and what is left. It reads this file at the start of every message. Type \`/init\` to create it.

## Project memories

Ask Forkwise to remember something "for this project" and the memory only applies inside it.`,
  },
  "files-and-uploads": {
    title: "Files and uploads",
    summary: "Attach files, get results back, download everything.",
    body: `## Attach files

Press the paperclip, drag files onto the message box, or paste images. Files are saved in the \`uploads\` folder of the chat or project. Images are shown to the model when it supports images.

## Results

When Forkwise makes something you will want, such as a video, a PDF or a spreadsheet, it shows it as a card with a preview and a **Download** button.

## Download everything

Use the download button in the chat header, or the zip button in the Files panel, to get the whole project.

## Limits

Each upload can be up to the size set by the server, 200 MB by default.`,
  },
  memory: {
    title: "Memory",
    summary: "What Forkwise remembers about you, and how to change it.",
    body: `Forkwise has long term memory that works in every chat.

## Saving

Say "remember …" and Forkwise saves a short fact, such as "my favourite number is 7" or "my site uses British English". It also saves lasting preferences you mention.

## Using

Saved memories are part of what Forkwise knows before it answers. Ask "what is my favourite number?" in a new chat and it knows.

## Forgetting

Say "forget …", or open **Settings → Memory** and delete it. You can also add memories there yourself.

## Instructions for every chat

For rules about how Forkwise should work with you, use **Settings → General → Instructions for every chat**.`,
  },
  abilities: {
    title: "Abilities: tools and skills",
    summary: "Forkwise can write tools for itself and keep them.",
    body: `When Forkwise needs a capability it will use again, it can give itself a new permanent tool.

## Tools

A tool is a small Python program with a name, a description and inputs. Forkwise writes it, tests it, and from then on can call it as \`my_<name>\` in any chat. Examples: a live price checker, a converter, a client for an API you use.

Ask directly: "make yourself a tool that checks the gold price". Or let Forkwise decide when a tool would help.

## Skills

A skill is a saved procedure in plain words, such as how to publish a post to your blog. Forkwise lists your skills and loads one when it fits the job.

## Managing

Open **Abilities** in the sidebar to see every tool and skill, read its code or instructions, turn it off or delete it.`,
  },
  connectors: {
    title: "Connectors (MCP)",
    summary: "Give Forkwise access to your other apps.",
    body: `Forkwise speaks the Model Context Protocol (MCP). Any MCP server reachable over HTTP can add tools.

## Add a connector

Open **Settings → Connectors**, enter a name, the server link and an access token if it needs one, and press **Connect**. Forkwise checks the connection and lists the tools it found.

## Using connector tools

Connector tools appear in every chat. Ask for what you need in plain words; Forkwise picks the right tool.

## Removing

Delete a connector in the same place. Its tools disappear from the next message on.`,
  },
  "project-settings": {
    title: "Project settings and hooks",
    summary: "Run commands automatically and block risky ones.",
    body: `Put a file at \`.forkwise/settings.json\` inside a project to control how Forkwise works there.

\`\`\`json
{
  "hooks": {
    "after_edit": "npx prettier --write {file}",
    "after_turn": "npm test"
  },
  "deny": ["rm -rf /", "git push --force"]
}
\`\`\`

## Hooks

- \`after_edit\` runs after every file Forkwise writes or edits. \`{file}\` becomes the file path. Its output goes back to Forkwise, so lint errors get fixed right away.
- \`after_turn\` runs when a task that changed files finishes.

## Blocked commands

Commands that contain any text in \`deny\` are refused.`,
  },

  "own-api-keys": {
    title: "Use your own API keys",
    summary: "Connect OpenAI, Anthropic, Gemini, OpenRouter or any OpenAI-compatible API and use your own models.",
    body: `Forkwise comes with models you can use right away. You can also connect your own provider and pay it directly.

## Connect a provider

1. Open **Settings, Model providers** and press **Connect an API**.
2. Pick a preset: OpenAI, Anthropic, OpenRouter, Google Gemini, DeepSeek, xAI, Groq or Mistral. The address is filled in for you. For anything else choose **Custom (OpenAI compatible)** and enter its base URL.
3. Paste your key and list the models you want, separated by commas, for example \`gpt-5, gpt-5-mini\`.
4. Press **Save**. Forkwise sends a one-word test request first and only saves the provider if it answers.

Your models then appear at the top of the model picker under **Your own providers**.

## What to know

- **Billing**: work on your own key is billed by that provider. It does not count toward your Forkwise daily allowance.
- **Privacy**: keys are encrypted at rest. After saving, only the last four characters are shown, and the key is never sent back to your browser.
- **No fallback**: if your provider is down or out of credit, the run stops with the provider's error instead of switching to another model, so you never pay twice.
- **Switch off**: turn a provider off to hide its models without deleting it. **Test** checks the key again at any time.
- **Tools**: the agent needs a model that supports tool calling (function calling). Most current models from the presets do.

## Local models

On forkwiseai.com the address must be a public **https** URL. If you [self-host Forkwise](/docs/self-hosting), set \`ALLOW_PRIVATE_PROVIDERS=1\` in the server settings and you can connect Ollama (\`http://localhost:11434/v1\`), LM Studio (\`http://localhost:1234/v1\`) or any server on your own network.`,
  },
  "self-hosting": {
    title: "Self-hosting",
    summary: "Run your own Forkwise from the open-source code, on a laptop or a server.",
    body: `The Forkwise core, the agent and the web app, is open source under the AGPL-3.0 license. The code is at [github.com/forkwiseai/Forkwise-AI](https://github.com/forkwiseai/Forkwise-AI).

## What you need

- Python 3.11 or newer and Node.js 20 or newer.
- An OpenAI-compatible model provider (OpenRouter, OpenAI, a local Ollama, and so on).
- Docker, if you want every chat to get its own isolated computer. Without Docker, commands run on the host, which is fine for a single user on a laptop.

## Run it on your laptop

\`\`\`bash
git clone https://github.com/forkwiseai/Forkwise-AI forkwise
cd forkwise/backend
cp .env.example .env
pip install -r requirements.txt
./run.sh
\`\`\`

Edit \`backend/.env\` before you start:

| Setting | For a laptop |
| --- | --- |
| \`SANDBOX\` | \`local\` (or \`docker\` after building the image) |
| \`DATA_DIR\` | \`./data\` |
| \`API_URL\` | \`http://localhost:5000\` |
| \`SITE_URL\` | \`http://localhost:5173\` |
| \`LLM_BASE_URL\` | your provider, for example \`https://openrouter.ai/api/v1\` |
| \`LLM_API_KEY\` | your provider key |
| \`LLM_MODELS\` | \`model-id=Label\`, separated by commas |

Then start the web app in a second terminal:

\`\`\`bash
cd forkwise/frontend
npm install
npm run dev
\`\`\`

Open http://localhost:5173 and register. Add your email to \`ADMIN_EMAILS\` to see the admin pages.

## Isolated computers with Docker

\`\`\`bash
docker build -t forkwise-sandbox backend/sandbox
\`\`\`

Set \`SANDBOX=docker\`. Each chat then gets its own container with the limits in \`SANDBOX_MEMORY\`, \`SANDBOX_CPUS\` and \`SANDBOX_IDLE_MINUTES\`.

## Run it on a server

On Ubuntu 22.04 or newer, with a domain pointed at the server:

\`\`\`bash
curl -fsSL https://raw.githubusercontent.com/forkwiseai/Forkwise-AI/main/backend/deploy/install.sh -o install.sh
sudo LLM_API_KEY=sk-... LLM_MODELS="model-id=Label" bash install.sh --api-domain api.example.com --site https://example.com
\`\`\`

The script installs the API as a service with nginx and HTTPS, builds the sandbox image and stores settings in \`/opt/forkwise/backend.env\`. Update later with \`sudo forkwise-update\`. Build the web app with \`npm run build\` in \`frontend\` (set \`VITE_API_URL\` to your API address) and serve \`frontend/dist\` from any static host.

## Local models

Set \`ALLOW_PRIVATE_PROVIDERS=1\` and each user can connect Ollama or LM Studio in **Settings, Model providers**. See [Use your own API keys](/docs/own-api-keys).

## Optional settings

Everything is in \`backend/.env.example\` with comments: email (SMTP), Google and GitHub sign in, web search (Brave or SearXNG), MySQL instead of SQLite, payments and per-plan daily limits. Set \`SECRET_KEY\` to a long random string on a server so stored secrets stay readable if the data folder moves.`,
  },

  "voice": {
    title: "Talk with Forkwise",
    summary: "Dictate messages, or have a spoken conversation where Forkwise answers out loud.",
    body: `## Dictation

Press the microphone in the message box and speak. Forkwise stops listening when you pause and puts what you said in the box, so you can check it before sending. Pick the language you speak in **Settings, Preferences, Voice**.

## Voice conversation

When the message box is empty, the round button on the right starts a voice conversation. Just talk:

- Forkwise listens, and when you stop speaking it sends what you said.
- It answers out loud, sentence by sentence, while the reply is still being written, so there is no long wait.
- Replies in a voice conversation are short and natural, like talking to a colleague. When a task needs real work, it says what it is doing, does it, and tells you the result.
- Interrupt at any time by speaking: it stops talking and listens.
- The mute button pauses the microphone. **Esc** or the red button ends the conversation, and everything you said stays in the chat as text.

Choose Forkwise's voice and hear a sample in **Settings, Preferences, Voice**.

## Voice in the API

The same speech features are available with an API key:

\`\`\`bash
# speech to text: send a recording, get the words back
curl https://api.forkwiseai.com/api/voice/transcribe \\
  -H "Authorization: Bearer $FORKWISE_KEY" \\
  -F audio=@question.webm -F language=en

# text to speech: get natural speech as MP3
curl https://api.forkwiseai.com/api/voice/speak \\
  -H "Authorization: Bearer $FORKWISE_KEY" -H "Content-Type: application/json" \\
  -d '{"text": "The build passed.", "voice": "coral"}' -o reply.mp3

# a spoken turn: send the words with "voice": true and the reply is written to be read aloud
curl https://api.forkwiseai.com/api/chats/CHAT_ID/messages \\
  -H "Authorization: Bearer $FORKWISE_KEY" -H "Content-Type: application/json" \\
  -d '{"content": "What is left on the plan?", "voice": true}'
\`\`\`

\`GET /api/voice\` tells you what the server supports and which voices it has. Recordings can be up to 25 MB; text to speak up to 4,000 characters.

## Self-hosting

Speech uses any OpenAI-compatible audio API. Set these in the server settings:

| Setting | Example |
| --- | --- |
| \`STT_BASE_URL\` | \`https://api.groq.com/openai/v1\` (Whisper large v3 turbo) or \`https://api.openai.com/v1\` |
| \`STT_API_KEY\` | the key for that service |
| \`TTS_BASE_URL\` | \`https://api.openai.com/v1\` |
| \`TTS_API_KEY\` | the key for that service |
| \`TTS_MODEL\` / \`TTS_VOICE\` | \`gpt-4o-mini-tts\` / \`coral\` |

Without them, dictation uses the browser's own speech recognition (Chrome, Edge and Safari) and replies are read with the browser's voices.`,
  },

}

export function docOrder() {
  const order = []
  for (const group of DOC_GROUPS) for (const slug of group.slugs) order.push(slug)
  return order
}
