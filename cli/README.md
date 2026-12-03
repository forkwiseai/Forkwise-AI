# Forkwise in your terminal

An AI engineer that works in the folder you run it in. It reads and edits your files and runs commands right
there, and shows every step as it goes.

## Install

Needs Node.js 18 or newer.

```
npm install -g https://github.com/hoomanyyy/forkwise-releases/releases/download/current/forkwise-cli.tgz
```

## Use

```
cd my-project
forkwise
```

The first run opens your browser to sign in: check that the code matches and approve. After that:

- type what you want, for example `add a contact page with a form that emails me`
- `Esc` stops the agent, `Ctrl+C` twice quits
- `/help` lists commands: `/new`, `/mode agent|plan|ask`, `/model`, `/web`, `/status`, `/logout`
- `forkwise "fix the failing tests"` starts with a message, `forkwise -p "..."` runs one task and exits

The agent can only touch the folder you started it in. `--ask` (or `/mode ask`) makes it ask before every
change and command. Conversations are kept per folder and also appear on forkwiseai.com.
