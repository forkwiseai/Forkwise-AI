// The live link that lets the agent work in this folder. The server sends file and command requests over a
// WebSocket (the same protocol as Forkwise Desktop); they run here, only inside the folder the CLI started in.
const os = require("os")
const path = require("path")
const WebSocket = require("ws")
const workspace = require("../../desktop-app/src/workspace")
const shell = require("../../desktop-app/src/shell")

const FOLDER_ACTIONS = ["fs_read", "fs_write", "fs_list", "fs_glob", "fs_grep", "job_start", "job_output", "job_kill", "shell"]

function socketUrl(base) {
  const clean = String(base).replace(/\/+$/, "")
  if (clean.startsWith("https://")) return "wss://" + clean.slice(8) + "/api/ws/desktop"
  if (clean.startsWith("http://")) return "ws://" + clean.slice(7) + "/api/ws/desktop"
  return "wss://" + clean + "/api/ws/desktop"
}

function samePath(a, b) {
  const left = path.resolve(String(a || ""))
  const right = path.resolve(String(b || ""))
  return process.platform === "win32" ? left.toLowerCase() === right.toLowerCase() : left === right
}

class Device {
  constructor({ server, token, root, version, onStatus, onAction }) {
    this.server = server
    this.token = token
    this.root = root
    this.version = version
    this.onStatus = onStatus || (() => {})
    this.onAction = onAction || (() => {})
    this.ws = null
    this.stopped = false
    this.delay = 1
    this.state = "connecting"
    this.ready = new Promise((resolve) => { this.markReady = resolve })
  }

  start() {
    this.stopped = false
    this.connect()
    return this
  }

  stop() {
    this.stopped = true
    clearTimeout(this.timer)
    shell.stopAll()
    shell.stopJobs()
    if (this.ws) {
      try { this.ws.close() } catch (problem) { /* already closed */ }
    }
  }

  status(state, note) {
    this.state = state
    this.onStatus(state, note || "")
  }

  connect() {
    if (this.stopped) return
    const ws = new WebSocket(socketUrl(this.server), { headers: { Authorization: "Bearer " + this.token, "User-Agent": "forkwise-cli" }, maxPayload: 32 * 1024 * 1024 })
    this.ws = ws
    ws.on("open", () => {
      ws.send(JSON.stringify({ type: "hello", version: "cli-" + this.version, platform: os.type() + " " + os.release(), hostname: os.hostname(), user: os.userInfo().username }))
    })
    ws.on("message", (raw) => {
      let message
      try { message = JSON.parse(raw.toString()) } catch (problem) { return }
      if (message.type === "welcome") {
        this.delay = 1
        this.status("online")
        this.markReady()
        return
      }
      if (message.id !== undefined) this.handle(message)
    })
    ws.on("unexpected-response", (request, reply) => {
      if (reply.statusCode === 401 || reply.statusCode === 403) {
        this.stopped = true
        this.status("refused", "The computer token was refused. Run forkwise login again.")
      }
    })
    ws.on("close", (code) => {
      if (this.ws !== ws) return
      if (code === 4401) {
        this.stopped = true
        this.status("refused", "This terminal was removed from your account. Run forkwise login again.")
        return
      }
      if (code === 4409) {
        this.status("replaced", "Another forkwise window took over this link. It reconnects when that one closes.")
      }
      if (this.stopped) return
      this.status("connecting", "Connection lost, retrying")
      this.timer = setTimeout(() => this.connect(), this.delay * 1000)
      this.delay = Math.min(this.delay * 2, 30)
    })
    ws.on("error", () => {})
  }

  reply(data) {
    if (this.ws && this.ws.readyState === 1) this.ws.send(JSON.stringify(data))
  }

  async handle(message) {
    const action = String(message.action || "")
    if (action === "info") {
      this.reply({ id: message.id, ok: true, text: "Forkwise terminal on " + os.hostname() + " (" + os.type() + " " + os.release() + "), working in " + this.root })
      return
    }
    if (FOLDER_ACTIONS.indexOf(action) === -1) {
      this.reply({ id: message.id, ok: false, text: "The terminal only works on files and commands in its folder. Use Forkwise Desktop to control the screen or browser." })
      return
    }
    const root = message.root || message.cwd
    if (!samePath(root, this.root)) {
      this.reply({ id: message.id, ok: false, text: "This terminal only works in " + this.root + "." })
      return
    }
    this.onAction(message)
    let result
    try {
      if (action === "shell") {
        let buffer = ""
        let timer = null
        const flush = () => {
          clearTimeout(timer)
          timer = null
          if (buffer) this.reply({ type: "output", id: message.id, text: buffer })
          buffer = ""
        }
        result = await shell.runShell(message.command || "", this.root, message.timeout, (text) => {
          buffer += text
          if (buffer.length > 16000) buffer = buffer.slice(-16000)
          if (!timer) timer = setTimeout(flush, 150)
        })
        flush()
      } else if (action === "fs_read") result = workspace.read(this.root, message.path, !!message.full)
      else if (action === "fs_write") result = workspace.write(this.root, message.path, message.content)
      else if (action === "fs_list") result = workspace.list(this.root, message.path, message.depth)
      else if (action === "fs_glob") result = workspace.glob(this.root, message.path, message.pattern)
      else if (action === "fs_grep") result = workspace.grep(this.root, message.path, message)
      else if (action === "job_start") result = { ok: true, text: "Started.", data: { id: shell.startJob(message.command || "", this.root) } }
      else if (action === "job_output") result = shell.jobOutput(message.job)
      else if (action === "job_kill") result = shell.killJob(message.job)
      result = await result
    } catch (problem) {
      result = { ok: false, text: String((problem && problem.message) || problem).slice(0, 1000) }
    }
    const answer = { id: message.id, ok: !!(result && result.ok), text: (result && result.text) || "" }
    if (result && result.data) answer.data = result.data
    if (result && result.image) answer.image = result.image
    this.reply(answer)
  }
}

module.exports = { Device, socketUrl, samePath }
