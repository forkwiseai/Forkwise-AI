// forkwise: Forkwise in your terminal. Run it in a project folder, say what you want, and the agent reads,
// edits and runs things right there, showing every step as it goes.
const os = require("os")
const path = require("path")
const readline = require("readline")
const { spawn } = require("child_process")
const config = require("./config")
const { client, ApiError } = require("./api")
const { Device } = require("./device")
const { c, G, logo, box, Screen, Markdown, short, width } = require("./ui")

const CLEAR = process.stdout.isTTY ? "\r\x1b[2K" : "\n"
const VERSION = typeof FORKWISE_VERSION === "string" ? FORKWISE_VERSION : "dev"
const MODES = { auto: "Agent", plan: "Plan", ask: "Ask first" }
const TOOL_NAMES = {
  read_file: "Read", write_file: "Write", edit_file: "Edit", multi_edit: "Edit", list_dir: "List", glob: "Find", grep: "Search",
  bash: "Run", todo_write: "Plan", web_search: "Web search", web_fetch: "Fetch", ask_user: "Question", task: "Helper",
  use_skill: "Skill", advisor: "Advisor", check_project: "Check", scaffold: "Scaffold", memory: "Memory", exit_plan_mode: "Plan ready",
}
const HELP = [
  ["/help", "this list"],
  ["/new", "start a new conversation in this folder"],
  ["/mode [agent|plan|ask]", "how much the agent may do on its own"],
  ["/model [name]", "list models, or switch"],
  ["/web", "open this conversation on forkwiseai.com"],
  ["/status", "account, folder, link and model"],
  ["/clear", "clear the screen"],
  ["/logout", "sign this terminal out"],
  ["/exit", "quit (or Ctrl+D)"],
]

const screen = new Screen()
let settings = config.load()

function fatal(text) {
  screen.stop()
  console.error(c.red(G.fail + " " + text))
  process.exit(1)
}

function openBrowser(url) {
  const command = process.platform === "win32" ? "cmd" : process.platform === "darwin" ? "open" : "xdg-open"
  const args = process.platform === "win32" ? ["/c", "start", "", url] : [url]
  try {
    spawn(command, args, { stdio: "ignore", detached: true }).unref()
  } catch (problem) {
    // the link is printed anyway
  }
}

// ---- sign in ----------------------------------------------------------------------------------------------

async function login() {
  const api = client(settings.server)
  const started = await api.post("/api/cli/start", { host: os.hostname(), platform: os.type() + " " + os.release() })
  console.log("")
  console.log(box([
    c.bold("Sign in to Forkwise"),
    "",
    "Your code: " + c.bold(c.accent(started.code)),
    "",
    "Opening " + c.under(started.url),
    c.gray("If it does not open, copy the link into your browser."),
  ], c.accent))
  openBrowser(started.url)
  screen.setActivity("Waiting for you to approve in the browser")
  const until = Date.now() + (started.expires_in || 600) * 1000
  while (Date.now() < until) {
    await new Promise((resolve) => setTimeout(resolve, (started.interval || 2) * 1000))
    let answer
    try {
      answer = await api.post("/api/cli/poll", { poll: started.poll })
    } catch (problem) {
      continue
    }
    if (answer.status === "approved") {
      screen.stop()
      settings = Object.assign(settings, { key: answer.api_key, device_token: answer.device_token, device_id: answer.device_id, server: answer.server || settings.server, site: answer.site, name: answer.name, email: answer.email })
      config.save(settings)
      console.log(c.mint(G.ok) + " Signed in as " + c.bold(answer.email) + "\n")
      return
    }
    if (answer.status === "denied") fatal("Sign-in was cancelled in the browser.")
    if (answer.status === "expired") fatal("The code expired. Run forkwise login again.")
  }
  fatal("The code expired. Run forkwise login again.")
}

// ---- one conversation in this folder ----------------------------------------------------------------------

class Session {
  constructor(folder) {
    this.folder = folder
    this.api = client(settings.server, settings.key)
    this.chatId = (settings.chats || {})[folder] || ""
    this.mode = settings.mode || "auto"
    this.model = settings.model || ""
    this.models = []
    this.running = null
    this.abort = null
    this.tools = {}
    this.md = new Markdown()
    this.line = ""
    this.lineTimer = null
    this.tokens = 0
    this.lastStep = -1
    this.linkState = "connecting"
  }

  async start() {
    let me
    try {
      me = await this.api.get("/api/cli/me")
    } catch (problem) {
      if (problem.status === 401 || problem.status === 403) {
        console.log(c.yellow("Your sign-in has expired."))
        await login()
        this.api = client(settings.server, settings.key)
        me = await this.api.get("/api/cli/me")
      } else throw problem
    }
    this.me = me
    this.models = me.models || []
    if (this.model && !this.models.some((item) => item.key === this.model)) this.model = ""
    this.device = new Device({
      server: settings.server, token: settings.device_token, root: this.folder, version: VERSION,
      onStatus: (state, note) => {
        this.linkState = state
        if (note && state !== "online") screen.log(c.yellow(G.note + " " + note))
      },
    }).start()
    await Promise.race([this.device.ready, new Promise((resolve) => setTimeout(resolve, 6000))])
  }

  modelLabel() {
    const found = this.models.find((item) => item.key === this.model)
    return found ? found.label : "default model"
  }

  header() {
    const home = os.homedir()
    const shown = this.folder.startsWith(home) ? "~" + this.folder.slice(home.length) : this.folder
    console.log(box([
      c.bold("Welcome" + (this.me.name ? ", " + this.me.name.split(" ")[0] : "")) + c.gray("  ·  forkwise " + VERSION),
      "",
      c.gray("folder ") + shown,
      c.gray("model  ") + this.modelLabel() + c.gray("   mode ") + MODES[this.mode] + c.gray("   link ") + (this.linkState === "online" ? c.mint("● connected") : c.yellow("● " + this.linkState)),
      "",
      c.gray("Say what you want built or fixed. ") + c.accent("/help") + c.gray(" for commands, ") + c.accent("Esc") + c.gray(" stops a run."),
    ], c.accent))
    if (this.chatId) console.log(c.gray("  Continuing your last conversation here. /new starts fresh.\n"))
    else console.log("")
  }

  async ensureChat() {
    if (this.chatId) {
      try {
        await this.api.get("/api/chats/" + this.chatId)
        return
      } catch (problem) {
        this.chatId = ""
      }
    }
    const made = await this.api.post("/api/chats", { kind: "code", mode: this.mode, model: this.model, local_path: this.folder, local_device: settings.device_id })
    this.chatId = made.chat.id
    settings.chats = Object.assign({}, settings.chats, { [this.folder]: this.chatId })
    config.save(settings)
  }

  // Streamed answer text is printed line by line so Markdown can be styled; a half line is shown after a pause.
  text(piece) {
    this.line += piece
    let cut
    while ((cut = this.line.indexOf("\n")) >= 0) {
      const done = this.line.slice(0, cut)
      this.line = this.line.slice(cut + 1)
      this.printLine(done)
    }
    clearTimeout(this.lineTimer)
    if (this.line && process.stdout.isTTY) {
      this.lineTimer = setTimeout(() => {
        if (!this.line) return
        screen.write(CLEAR + this.lead() + this.line)
        this.partial = true
      }, 250)
    }
  }

  // The first line of an answer sits next to its bullet; the rest are indented under it.
  lead() {
    return this.firstLine ? c.accent(G.dot) + " " : "  "
  }

  printLine(text) {
    clearTimeout(this.lineTimer)
    screen.write((this.partial ? CLEAR : "") + this.lead() + this.md.line(text) + "\n")
    this.firstLine = false
    this.partial = false
  }

  flushText() {
    clearTimeout(this.lineTimer)
    if (this.line) this.printLine(this.line)
    this.line = ""
    this.partial = false
  }

  toolTitle(name, args) {
    const label = TOOL_NAMES[name] || name.replace(/_/g, " ")
    const target = args && (args.path || args.file_path || args.command || args.pattern || args.query || args.url || args.question || args.name || args.description)
    return c.bold(label) + (target ? c.gray("(") + short(target, Math.max(30, width() - 24)) + c.gray(")") : "")
  }

  event(event) {
    const type = event.type
    if (type === "step") {
      screen.setActivity("Thinking")
      return
    }
    if (type === "reasoning") {
      screen.setActivity("Thinking")
      return
    }
    if (type === "text") {
      if (event.step !== this.lastStep) {
        this.flushText()
        this.lastStep = event.step
        this.md = new Markdown()
        screen.log("")
        this.firstLine = true
      }
      screen.setActivity("")
      this.text(event.text || "")
      return
    }
    if (type === "tool_start") {
      this.flushText()
      this.tools[event.id] = { name: event.name, args: event.args || {}, lines: 0, started: Date.now() }
      screen.log("\n" + c.sky(G.tool) + " " + this.toolTitle(event.name, event.args))
      screen.setActivity("Working: " + (TOOL_NAMES[event.name] || event.name.replace(/_/g, " ")))
      return
    }
    if (type === "tool_output") {
      const tool = this.tools[event.id]
      if (!tool) return
      for (const raw of String(event.text || "").split("\n")) {
        if (!raw.trim()) continue
        tool.lines = tool.lines + 1
        if (tool.lines <= 12) screen.log(c.gray("  " + G.bar + " " + short(raw, width() - 6)))
        else if (tool.lines === 13) screen.log(c.gray("  " + G.bar + " …"))
      }
      return
    }
    if (type === "tool_end") {
      const tool = this.tools[event.id] || { name: "", args: {} }
      const elapsed = (Date.now() - (tool.started || Date.now())) / 1000
      const seconds = elapsed >= 0.2 ? "  " + elapsed.toFixed(1) + "s" : ""
      const summary = this.summary(tool, event)
      screen.log("  " + c.gray(G.branch) + " " + (event.ok ? c.mint(G.ok) : c.red(G.fail)) + " " + (event.ok ? c.gray(summary) : c.red(summary)) + c.gray(seconds))
      screen.setActivity("Thinking")
      return
    }
    if (type === "todos") {
      this.flushText()
      const lines = (event.todos || []).slice(0, 12).map((item) => {
        const state = item.status === "completed" ? c.mint(G.done) : item.status === "in_progress" ? c.peach(G.doing) : c.gray(G.todo)
        const text = item.content || item.title || ""
        return "  " + state + " " + (item.status === "completed" ? c.gray(text) : text)
      })
      if (lines.length) screen.log("\n" + c.sky(G.tool) + " " + c.bold("Plan") + "\n" + lines.join("\n"))
      return
    }
    if (type === "notice") {
      this.flushText()
      screen.log(c.gray("  " + G.note + " " + short(event.text, width() - 6)))
      return
    }
    if (type === "file" && event.file) {
      screen.log(c.gray("  " + G.note + " made " + event.file))
      return
    }
    if (type === "preview" && event.url) {
      screen.log("\n" + c.mint("  Preview: ") + c.under(event.url))
      return
    }
    if (type === "usage") {
      this.tokens = (event.tokens_in || 0) + (event.tokens_out || 0)
      return
    }
    if (type === "error") {
      this.flushText()
      screen.log("\n" + c.red(G.fail + " " + (event.text || "Something went wrong.")))
      return
    }
    if (type === "waiting") {
      this.flushText()
      screen.setActivity("")
      this.waiting(event)
      return
    }
    if (type === "done") {
      this.flushText()
      screen.stop()
      const seconds = Math.round((Date.now() - this.runStarted) / 1000)
      const time = seconds >= 60 ? Math.floor(seconds / 60) + "m " + (seconds % 60) + "s" : seconds + "s"
      const tokens = this.tokens > 999 ? (this.tokens / 1000).toFixed(1) + "k" : String(this.tokens)
      const word = event.status === "done" ? c.mint(G.ok + " Done") : event.status === "stopped" ? c.yellow("■ Stopped") : c.red(G.fail + " " + (event.status || "Ended"))
      screen.log("\n" + word + c.gray("  ·  " + time + "  ·  " + tokens + " tokens") + "\n")
    }
  }

  summary(tool, event) {
    const text = String(event.text || "")
    const meta = event.meta || {}
    if (!event.ok) return short(text.split("\n")[0] || "Failed", width() - 20)
    if (tool.name === "read_file") return (text.match(/\n/g) || []).length + " lines"
    if (tool.name === "write_file") return "wrote " + ((tool.args.content || "").split("\n").length) + " lines"
    if (tool.name === "edit_file" || tool.name === "multi_edit") return meta.added !== undefined ? "+" + meta.added + " −" + (meta.removed || 0) : "edited"
    if (tool.name === "bash") {
      const exit = text.match(/exit code (\d+)/)
      return exit ? "exit " + exit[1] : "done"
    }
    if (tool.name === "grep" || tool.name === "glob") return (text.trim() ? text.trim().split("\n").length : 0) + " results"
    return short(text.split("\n")[0] || "done", Math.max(30, width() - 30))
  }

  waiting(event) {
    const respond = (value) => this.api.post("/api/runs/" + this.running + "/respond", { id: event.id, value }).catch(() => {})
    if (event.kind === "approval") {
      const title = this.toolTitle(event.name, event.args)
      screen.log("\n" + c.yellow("? ") + "Allow " + title + c.yellow(" ?"))
      if (event.args && event.args.command) screen.log(c.gray("  " + G.bar + " ") + c.mint(short(event.args.command, width() - 6)))
      this.ask(c.gray("  [y] yes   ") + (event.always ? c.gray("[a] always   ") : "") + c.gray("[n] no › "), (answer) => {
        const key = answer.trim().toLowerCase()
        const value = key.startsWith("a") && event.always ? "always" : key.startsWith("y") || key === "" ? "allow" : key.startsWith("n") ? "deny" : answer.trim()
        screen.log(c.gray("  " + G.branch + " " + (value === "deny" ? "denied" : value === "always" ? "always allowed" : value === "allow" ? "allowed" : "denied: " + value)))
        respond(value)
      })
      return
    }
    if (event.kind === "question") {
      screen.log("\n" + c.yellow("? ") + c.bold(event.question || "Question"))
      const options = event.options || []
      options.forEach((option, index) => screen.log("  " + c.accent(String(index + 1)) + ". " + option))
      this.ask(c.gray(options.length ? "  number or your own answer › " : "  your answer › "), (answer) => {
        const index = parseInt(answer, 10)
        const value = options.length && index >= 1 && index <= options.length ? options[index - 1] : answer.trim()
        screen.log(c.gray("  " + G.branch + " " + value))
        respond(value)
      })
    }
  }

  async send(text) {
    await this.ensureChat()
    this.tools = {}
    this.tokens = 0
    this.lastStep = -1
    this.runStarted = Date.now()
    screen.setActivity("Starting")
    const sent = await this.api.post("/api/chats/" + this.chatId + "/messages", { content: text, mode: this.mode, model: this.model })
    if (sent.queued) {
      screen.log(c.gray("  " + G.note + " Added to the running task; the agent reads it at its next step."))
      return
    }
    this.running = sent.run_id
    this.abort = new AbortController()
    let after = 0
    let finished = false
    for (let attempt = 0; attempt < 6 && !finished; attempt++) {
      try {
        await this.api.events(this.running, after, (event) => {
          after = Math.max(after, (event.seq || 0) + 1)
          if (event.type === "done") finished = true
          this.event(event)
        }, this.abort.signal)
        finished = true
      } catch (problem) {
        if (this.abort.signal.aborted) break
        if (problem instanceof ApiError && problem.status === 404) break
        screen.setActivity("Reconnecting")
        await new Promise((resolve) => setTimeout(resolve, 1500 * (attempt + 1)))
      }
    }
    this.flushText()
    screen.stop()
    this.running = null
    this.abort = null
  }

  async stop() {
    if (!this.running) return false
    const id = this.running
    screen.setActivity("Stopping")
    try {
      await this.api.post("/api/runs/" + id + "/stop", {})
    } catch (problem) {
      if (this.abort) this.abort.abort()
    }
    return true
  }

  async command(line) {
    const [name, ...rest] = line.trim().split(/\s+/)
    const arg = rest.join(" ").trim()
    if (name === "/help") {
      console.log(HELP.map(([cmd, text]) => "  " + c.accent(cmd.padEnd(24)) + c.gray(text)).join("\n") + "\n")
    } else if (name === "/new") {
      this.chatId = ""
      settings.chats = Object.assign({}, settings.chats)
      delete settings.chats[this.folder]
      config.save(settings)
      console.log(c.mint(G.ok) + " New conversation. Say what you want.\n")
    } else if (name === "/mode") {
      const wanted = { agent: "auto", auto: "auto", plan: "plan", ask: "ask" }[arg.toLowerCase()]
      if (!wanted) {
        console.log("  " + Object.entries(MODES).map(([key, label]) => (key === this.mode ? c.accent("● " + label) : c.gray("○ " + label))).join("   ") + c.gray("   (/mode agent | plan | ask)") + "\n")
        return
      }
      this.mode = wanted
      settings.mode = wanted
      config.save(settings)
      console.log(c.mint(G.ok) + " Mode: " + MODES[wanted] + "\n")
    } else if (name === "/model") {
      if (!arg) {
        console.log(this.models.map((item, index) => "  " + (item.key === this.model ? c.accent("●") : c.gray("○")) + " " + c.gray(String(index + 1).padStart(2) + ".") + " " + item.label + (item.vision ? c.gray("  · sees images") : "")).join("\n") || c.gray("  No models are set up."))
        console.log(c.gray("  /model <number or name> to switch\n"))
        return
      }
      const index = parseInt(arg, 10)
      const found = index >= 1 && index <= this.models.length ? this.models[index - 1] : this.models.find((item) => item.label.toLowerCase().includes(arg.toLowerCase()) || item.key === arg)
      if (!found) {
        console.log(c.red(G.fail) + " No model matches " + arg + "\n")
        return
      }
      this.model = found.key
      settings.model = found.key
      config.save(settings)
      console.log(c.mint(G.ok) + " Model: " + found.label + "\n")
    } else if (name === "/web") {
      const url = (settings.site || "https://forkwiseai.com") + (this.chatId ? "/app/c/" + this.chatId : "/app")
      openBrowser(url)
      console.log(c.gray("  " + url) + "\n")
    } else if (name === "/status") {
      console.log("  " + c.gray("account ") + (this.me.email || "") + "\n  " + c.gray("folder  ") + this.folder + "\n  " + c.gray("link    ") + this.linkState + "\n  " + c.gray("model   ") + this.modelLabel() + "\n  " + c.gray("mode    ") + MODES[this.mode] + "\n  " + c.gray("server  ") + settings.server + "\n")
    } else if (name === "/clear") {
      process.stdout.write("\x1b[2J\x1b[3J\x1b[H")
    } else if (name === "/logout") {
      settings = { server: settings.server, chats: {}, mode: settings.mode, model: "" }
      config.save(settings)
      console.log(c.mint(G.ok) + " Signed out.")
      process.exit(0)
    } else if (name === "/exit" || name === "/quit") {
      this.device.stop()
      process.exit(0)
    } else {
      console.log(c.red(G.fail) + " Unknown command " + name + ". " + c.gray("/help lists them.") + "\n")
    }
  }
}

// ---- the prompt -----------------------------------------------------------------------------------------------

function prompt(session) {
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout, terminal: true, historySize: 200 })
  session.ask = (question, done) => {
    session.pendingAnswer = done
    rl.setPrompt(question)
    rl.prompt()
  }
  let lastInterrupt = 0
  const ready = () => {
    rl.setPrompt(c.accent(G.prompt) + " ")
    console.log(c.gray(G.line.repeat(width())))
    rl.prompt()
  }

  if (process.stdin.isTTY) {
    readline.emitKeypressEvents(process.stdin)
    process.stdin.on("keypress", (str, key) => {
      if (key && key.name === "escape" && session.running) session.stop()
    })
  }

  rl.on("SIGINT", async () => {
    if (session.running) {
      await session.stop()
      return
    }
    const now = Date.now()
    if (now - lastInterrupt < 1500) {
      session.device.stop()
      console.log("")
      process.exit(0)
    }
    lastInterrupt = now
    console.log(c.gray("\n  Press Ctrl+C again to quit."))
    rl.prompt()
  })

  rl.on("line", async (input) => {
    if (session.pendingAnswer) {
      const done = session.pendingAnswer
      session.pendingAnswer = null
      done(input)
      return
    }
    let text = input
    while (text.endsWith("\\")) {
      text = text.slice(0, -1) + "\n" + (await new Promise((resolve) => {
        rl.question(c.gray("  … "), resolve)
      }))
    }
    if (!text.trim()) {
      rl.prompt()
      return
    }
    if (session.running) {
      try {
        await session.api.post("/api/chats/" + session.chatId + "/messages", { content: text })
        console.log(c.gray("  " + G.note + " The agent reads this at its next step."))
      } catch (problem) {
        console.log(c.red(G.fail + " " + problem.message))
      }
      return
    }
    if (text.trim().startsWith("/")) {
      await session.command(text)
      ready()
      return
    }
    try {
      await session.send(text)
    } catch (problem) {
      screen.stop()
      console.log(c.red(G.fail + " " + problem.message) + "\n")
    }
    ready()
  })
  rl.on("close", () => {
    session.device.stop()
    console.log("")
    process.exit(0)
  })
  ready()
}

// ---- entry ----------------------------------------------------------------------------------------------------

function parseArgs(argv) {
  const options = { prompt: "", print: false, folder: process.cwd(), newChat: false, mode: "", command: "" }
  for (let index = 0; index < argv.length; index++) {
    const arg = argv[index]
    if (arg === "-p" || arg === "--print") {
      options.print = true
      options.prompt = argv[++index] || ""
    }
    else if (arg === "-C" || arg === "--cwd") options.folder = path.resolve(argv[++index] || ".")
    else if (arg === "--new") options.newChat = true
    else if (arg === "--plan") options.mode = "plan"
    else if (arg === "--ask") options.mode = "ask"
    else if (arg === "--server") settings.server = argv[++index] || settings.server
    else if (arg === "-v" || arg === "--version") options.command = "version"
    else if (arg === "-h" || arg === "--help") options.command = "help"
    else if (!arg.startsWith("-") && !options.command && ["login", "logout", "status", "help", "version"].includes(arg)) options.command = arg
    else if (!arg.startsWith("-")) options.prompt = (options.prompt ? options.prompt + " " : "") + arg
  }
  return options
}

function usage() {
  console.log([
    "",
    "  " + c.bold("forkwise") + c.gray(" " + VERSION) + "  An AI engineer that works in this folder.",
    "",
    "  " + c.accent("forkwise") + "                 start in the current folder",
    "  " + c.accent("forkwise \"fix the tests\"") + "  start and send a first message",
    "  " + c.accent("forkwise -p \"...\"") + "        run one task and print the result (for scripts)",
    "  " + c.accent("forkwise login") + "           sign this computer in",
    "  " + c.accent("forkwise logout") + "          sign it out",
    "",
    "  " + c.gray("--new  new conversation    --plan / --ask  safer modes    -C <folder>  another folder"),
    "",
  ].join("\n"))
}

async function main() {
  const options = parseArgs(process.argv.slice(2))
  if (options.command === "version") return console.log(VERSION)
  if (options.command === "help") return usage()
  const major = parseInt(process.versions.node.split(".")[0], 10)
  if (major < 18) fatal("forkwise needs Node.js 18 or newer (you have " + process.versions.node + ").")
  if (options.command === "logout") {
    config.save({ server: settings.server, chats: {}, mode: settings.mode, model: "" })
    return console.log(c.mint(G.ok) + " Signed out.")
  }
  if (options.command === "login" || !settings.key || !settings.device_token) {
    if (process.stdout.isTTY) await logo(true)
    await login()
    if (options.command === "login") return
  }
  const session = new Session(options.folder)
  if (options.mode) session.mode = options.mode
  if (options.newChat) session.chatId = ""
  try {
    await session.start()
  } catch (problem) {
    fatal(problem.message)
  }
  if (options.print || (options.prompt && !process.stdout.isTTY)) {
    await session.send(options.prompt)
    session.device.stop()
    process.exit(0)
  }
  if (options.command !== "login" && process.stdout.isTTY) await logo(true)
  session.header()
  if (options.prompt) {
    console.log(c.accent(G.prompt) + " " + options.prompt)
    try {
      await session.send(options.prompt)
    } catch (problem) {
      screen.stop()
      console.log(c.red(G.fail + " " + problem.message))
    }
  }
  prompt(session)
}

main().catch((problem) => fatal((problem && problem.message) || String(problem)))
