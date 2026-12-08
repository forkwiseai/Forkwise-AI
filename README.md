<div align="center">

<a href="https://forkwiseai.com"><img src="frontend/public/logo.svg" width="88" height="88" alt="Forkwise logo"></a>

# Forkwise

### The open-source AI engineer that plans, builds, runs and checks real projects.

Describe the app, site or fix you want. Forkwise plans it, writes the code on its own computer, runs it, opens it in a browser, tests it and keeps going until it actually works.

[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-2bb673?style=flat-square)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/forkwiseai/Forkwise-AI?style=flat-square&color=7c5cff)](https://github.com/forkwiseai/Forkwise-AI/stargazers)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-f59e0b?style=flat-square)](CONTRIBUTING.md)
[![Website](https://img.shields.io/badge/try%20it-forkwiseai.com-1a1915?style=flat-square)](https://forkwiseai.com)

[**Try it free**](https://forkwiseai.com) · [**Download the desktop app**](https://github.com/hoomanyyy/forkwise-releases/releases/tag/current) · [**Self-host**](#-self-host-in-5-minutes) · [**Docs**](https://forkwiseai.com/docs) · [**API**](https://forkwiseai.com/developers)

<br>

<img src="frontend/public/site/demo.gif" alt="Forkwise in action: describe an app, watch it write the code, install packages, build it and test it in a browser" width="100%">

</div>

<br>

## Why Forkwise

Most AI coding tools write code and hand it back to you. Forkwise **finishes the job**:

- 🖥️ **It has a real computer.** Every chat gets an isolated Linux machine. It installs packages, starts servers, runs tests and opens your app in a browser, then fixes what breaks.
- ✅ **It checks its own work.** Every edit is compiled and type-checked on the spot, and before it may say "done" an automatic review looks at what really happened: unfinished tasks, failed builds, apps that were never started, giant single files. If anything is wrong, it goes back to work.
- 🧠 **Cheap models, smart moments.** A free or low-cost model does the steps and asks a stronger **advisor** model only when it matters: choosing an approach, getting unstuck, a last look before finishing.
- 👀 **Nothing happens behind your back.** Every read, edit, command and test shows up live, grouped into clear steps, next to a workspace with preview, files, changes, terminals and the plan.
- 🔑 **Bring any model.** Use Claude, GPT, Gemini, DeepSeek, Qwen, Llama, Mistral, Kimi and more, or connect **your own API key** and even **local models** through Ollama or LM Studio.
- 💻 **It works where you work.** In the browser, in a Cursor-style desktop app on your own folders, from your phone, or from your own code through the API.
- 🔓 **It is yours.** The agent and the web app are open source under AGPL-3.0, the same core that runs [forkwiseai.com](https://forkwiseai.com). Read it, host it, change it.

### The problem it solves

AI tools are good at writing code. Getting from an idea to **something that works, is checked, and is live** is still on you: running it, testing it, fixing it, deploying it, and doing it again tomorrow. And most agents only do that well with the most expensive model.

Forkwise is built for that whole road, for developers and for people who are not:

| | Built for | Where it works | Models | What you have at the end |
| --- | --- | --- | --- | --- |
| Claude Code | Developers, terminal and IDE | Your machine or Anthropic's cloud | Claude | Code changes and pull requests |
| Cursor | Developers writing code with AI help | A code editor on your machine | Many | Edits in your editor |
| Cloud coding agents | Engineering teams handing off tickets | The vendor's cloud | The vendor's | Pull requests |
| OpenCode | Developers, terminal | Your machine | Any | Code changes |
| **Forkwise** | **Anyone with a project** | **Browser, desktop, phone, Chrome, API, with a Linux machine per chat** | **Any, with failover, and cheap models do real work** | **A running result with a proof card: the app, site, video, game or automation, tested and live** |

What only Forkwise puts together:

- **Proof, not promises.** Every task ends with a proof card: what was run, what was tested, which pages were opened, screenshots. "Done" has to be shown.
- **It finishes with cheap models.** An advisor for the hard moments, failover when a model is out of credit (shown in the model list, in plain words), a guard that throws away garbled output and asks again, and loop detection that stops a stuck agent.
- **More than code, in one place.** A design canvas with artboards and pinned comments, a video engine with characters, worlds and composed music, real games (Phaser, three.js, Godot, Unity), a database viewer, deep web research, and automations that keep improving a project every few hours, push to a branch and deploy to your own server.

<br>

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">

### Watch it work, step by step
Long runs stay readable: steps are grouped into one line you can open into a card, with diffs, command output and timings.

<img src="frontend/public/site/app-chat.webp" alt="A chat with grouped steps: files written, tests run, preview opened">

</td>
<td width="50%" valign="top">

### Desktop app: an editor built around the agent
File explorer, Monaco tabs, real terminals and the agent on the right. Switch between **this computer** and **the cloud** from the title bar. A free download for Windows, macOS and Linux.

<img src="frontend/public/site/desktop-chat.webp" alt="Forkwise Desktop with the editor, terminal and agent">

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Your own API keys
Connect OpenAI, Anthropic, Gemini, OpenRouter, DeepSeek, xAI, Groq, Mistral or any OpenAI-compatible endpoint. Keys are tested, encrypted and never shown again.

<img src="frontend/public/site/app-providers.webp" alt="Connecting your own API provider">

</td>
<td width="50%" valign="top">

### Every model, one picker
Grouped by maker, with search, context sizes and a thinking level. Your own providers sit at the top.

<img src="frontend/public/site/app-models.webp" alt="The model picker grouped by maker">

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 26 expert skills
Step-by-step playbooks written the way senior engineers work: full stack apps, frontend design, APIs, databases, debugging, code review, security audits, performance, deploys, research and data analysis.

<img src="frontend/public/site/app-skills.webp" alt="Built-in skills">

</td>
<td width="50%" valign="top">

### Plugins and connectors
GitHub, Google, any MCP server, plus a directory of featured connectors and ready-made workflows.

<img src="frontend/public/site/app-plugins.webp" alt="The plugin directory">

</td>
</tr>
</table>

### Rules, hooks and helpers for your project
One file, `.forkwise/settings.json`, decides what the agent may do and what runs around it, and helper agents of your own live next to it:

```jsonc
{
  "permissions": {
    "allow": ["bash(npm *)", "bash(git status*)"],
    "ask":   ["bash(git push*)"],
    "deny":  ["bash(*rm -rf*)", "write_file(.env*)"]
  },
  "hooks": {
    "before_tool": [{ "match": "bash", "command": "./scripts/guard.sh" }],   // exit 2 refuses the call
    "after_tool":  [{ "match": "write_file|edit_file", "command": "npx eslint {file}" }],
    "on_prompt":   [{ "command": "cat docs/CONTEXT.md" }],                  // handed to the model with your message
    "after_turn":  "npm test"
  }
}
```

```markdown
<!-- .forkwise/agents/migrator.md -->
---
name: migrator
description: Writes and runs database migrations, then checks the schema.
tools: read_file, edit_file, write_file, bash
model: fast
---
You write migrations that can be rolled back...
```

Built in are **explore**, **general**, **reviewer** and **tester**; read-only helpers started together run side by side. The **monitor** tool waits on a server until it prints `ready` (or fails), so nothing spins in sleep loops.

**And also:** voice conversations (talk, and it answers out loud) · checkpoints on every message (go back and your files come back too) · Agent, Plan and Ask-first modes · memory across chats · projects with their own instructions · scheduled tasks · encrypted secrets · image and video generation · Forkwise for Chrome · desktop and Android apps · a public API with live event streams.

<br>

## 🚀 Get started

| | |
| --- | --- |
| **Use it now** | Sign up free at [forkwiseai.com](https://forkwiseai.com). Nothing to install. |
| **Desktop app** | Windows, macOS and Linux from [forkwise-releases](https://github.com/hoomanyyy/forkwise-releases/releases/tag/current). |
| **Android** | The APK is on the same [download page](https://github.com/hoomanyyy/forkwise-releases/releases/tag/current). |
| **Self-host** | Run the open-source core in a few minutes, below. |

<br>

## 🏠 Self-host in 5 minutes

You need **Python 3.11+**, **Node.js 20+** and a key from any OpenAI-compatible provider (or a local Ollama).

```bash
git clone https://github.com/forkwiseai/Forkwise-AI forkwise
cd forkwise/backend
cp .env.example .env
```

Set these in `backend/.env`:

```ini
SANDBOX=local                       # or "docker" for an isolated computer per chat
DATA_DIR=./data
API_URL=http://localhost:5000
SITE_URL=http://localhost:5173
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=sk-...
LLM_MODELS=anthropic/claude-sonnet-4.5=Claude Sonnet 4.5,openai/gpt-5=GPT-5
```

Start the API, then the web app in a second terminal:

```bash
pip install -r requirements.txt && ./run.sh          # http://localhost:5000

cd ../frontend && npm install && npm run dev         # open http://localhost:5173
```

<details>
<summary><b>Isolated computers with Docker</b></summary>

```bash
docker build -t forkwise-sandbox backend/sandbox
```

Set `SANDBOX=docker`. Each chat then runs in its own container, limited by `SANDBOX_MEMORY`, `SANDBOX_CPUS` and `SANDBOX_IDLE_MINUTES`.

</details>

<details>
<summary><b>Production server (one command)</b></summary>

On Ubuntu or Debian (or a dnf-based distribution), with a domain pointed at the server:

```bash
curl -fsSL https://raw.githubusercontent.com/forkwiseai/Forkwise-AI/main/backend/deploy/install.sh -o install.sh
sudo LLM_API_KEY=sk-... LLM_MODELS="model-id=Label" \
  bash install.sh --api-domain api.example.com --site https://example.com
```

It installs the API as a service behind nginx with HTTPS, builds the sandbox image and keeps settings in `/opt/forkwise/backend.env`. Update any time with `sudo forkwise-update`. Build the web app with `npm run build` (set `VITE_API_URL`) and serve `frontend/dist` from any static host.

</details>

<details>
<summary><b>Local models (Ollama, LM Studio)</b></summary>

Set `ALLOW_PRIVATE_PROVIDERS=1` in `backend/.env`, then in **Settings → Model providers → Connect an API** choose *Custom (OpenAI compatible)* with `http://localhost:11434/v1` (Ollama) or `http://localhost:1234/v1` (LM Studio). Pick a model that supports tool calling.

</details>

Everything else (email, Google and GitHub sign-in, web search, MySQL, payments, plan limits) is documented in [`backend/.env.example`](backend/.env.example) and the [self-hosting guide](https://forkwiseai.com/docs/self-hosting).

<br>

## 🔌 Use it from your own code

```bash
# 1. start a chat
curl https://api.forkwiseai.com/api/chats \
  -H "Authorization: Bearer $FORKWISE_KEY" -H "Content-Type: application/json" -d '{}'

# 2. give it a task
curl https://api.forkwiseai.com/api/chats/CHAT_ID/messages \
  -H "Authorization: Bearer $FORKWISE_KEY" -H "Content-Type: application/json" \
  -d '{"content": "Build a REST API for a todo app with tests"}'

# 3. watch every step, live (server-sent events)
curl -N https://api.forkwiseai.com/api/runs/RUN_ID/events -H "Authorization: Bearer $FORKWISE_KEY"
```

Fix failures from CI, send reports from a cron job, or add an AI engineer to your own product. See the [API reference](https://forkwiseai.com/docs/api).

<br>

## 🧱 How it is built

```mermaid
flowchart LR
  subgraph Clients
    W[Web app<br/>React + Vite]
    D[Desktop app<br/>Electron + Monaco]
    M[Android app<br/>Expo]
    A[Your code<br/>REST + SSE]
  end
  subgraph Server["API server (FastAPI)"]
    R[Agent loop<br/>tools · skills · memory]
    E[Event engine<br/>rules · hooks · code checks]
    V[Review before finishing]
    H[Helpers · advisor]
    P[Model router<br/>failover · your own keys]
  end
  W & M & A --> Server
  R <--> E
  R --> H
  D -- "cloud chats" --> Server
  D -. "this computer" .-> L[(Your folders<br/>and terminal)]
  R --> S[(Sandbox per chat<br/>Docker: shell, browser, preview)]
  P --> LLM[(Any OpenAI-compatible<br/>model)]
```

| Folder | What lives there |
| --- | --- |
| [`backend/`](backend) | FastAPI server: auth, chats, the agent loop and its 32 tools, 26 skills, MCP, checkpoints, schedules, billing, the public API |
| [`backend/app/agent/`](backend/app/agent) | The agent itself: the loop (`runs.py`), the event engine every tool call passes through (`engine.py`), code checks after edits (`codecheck.py`), helper agents (`agents.py`), the advisor (`advisor.py`) and the tools |
| [`backend/sandbox/`](backend/sandbox) | The Docker image every chat runs in: Python, Node, a headless browser, the preview proxy |
| [`backend/deploy/`](backend/deploy) | One-command server install, updates, nginx and firewall |
| [`frontend/`](frontend) | The web app: chat, workspace, projects, settings and admin |

#### How a tool call travels

Every step the agent takes goes through one chain of handlers, outermost first, so a lower-trust layer can never get around a higher one:

```
tool.check:  policy (your permission rules) → builtin → user (your before_tool hooks) → the mode's own decision
tool.call:   builtin (code check after edits) → user (after_tool hooks) → the tool itself
prompt.submit, turn.end: your on_prompt and after_turn hooks
```

A handler that crashes is skipped, except a safety rule, which then refuses the call. The same chain runs for helper agents, so a rule you set holds for them too.

### What is open and what is not

This repository is the **Forkwise core**: everything you need to run your own Forkwise. The desktop app, the Android app and the forkwiseai.com website are built on top of it and are distributed as free downloads, not as source. They talk to the core through the same public API that is documented here.

<br>

## 🤝 Contributing

Bug fixes, new skills, new tools, docs and translations are all welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) to get set up, then pick an [issue](https://github.com/forkwiseai/Forkwise-AI/issues) or open one to discuss your idea. Small pull requests are merged fastest.

Found a security problem? Please report it privately, see [SECURITY.md](SECURITY.md).

<br>

## ⭐ Support the project

If Forkwise saves you time, **star the repo**. It helps more people find it, and it keeps us building in the open.

<a href="https://star-history.com/#forkwiseai/Forkwise-AI&Date">
  <img src="https://api.star-history.com/svg?repos=forkwiseai/Forkwise-AI&type=Date" alt="Star history" width="600">
</a>

<br>

## License

[GNU AGPL-3.0](LICENSE). Use it, self-host it and change it freely. If you offer a modified version to others as a network service, the AGPL asks you to publish your changes under the same license. For a commercial license without that obligation, contact support@forkwiseai.com.

The Forkwise name and logo are trademarks and are not covered by the license; please give your fork its own name.
