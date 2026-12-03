// Terminal drawing: colours, the logo, a live activity line with a spinner, and line-by-line Markdown.
// Plain ANSI escapes, no dependencies, so the CLI is one file that runs anywhere Node runs.

const out = process.stdout
const COLOR = out.isTTY && !process.env.NO_COLOR && process.env.TERM !== "dumb"
const ASCII = process.env.FORKWISE_ASCII === "1"

function code(open, close) {
  return (text) => (COLOR ? "\x1b[" + open + "m" + text + "\x1b[" + close + "m" : String(text))
}
function rgb(r, g, b) {
  return (text) => (COLOR ? "\x1b[38;2;" + r + ";" + g + ";" + b + "m" + text + "\x1b[39m" : String(text))
}

const c = {
  bold: code(1, 22), dim: code(2, 22), italic: code(3, 23), under: code(4, 24),
  red: code(31, 39), green: code(32, 39), yellow: code(33, 39), blue: code(34, 39), magenta: code(35, 39), cyan: code(36, 39), gray: code(90, 39),
  accent: rgb(139, 125, 255), mint: rgb(94, 224, 138), peach: rgb(255, 170, 120), sky: rgb(120, 190, 255),
}

const G = ASCII
  ? { dot: "*", tool: ">", ok: "+", fail: "x", branch: "`-", bar: "|", prompt: ">", note: "-", todo: "[ ]", done: "[x]", doing: "[~]", line: "-" }
  : { dot: "●", tool: "⏺", ok: "✓", fail: "✗", branch: "⎿", bar: "│", prompt: "❯", note: "※", todo: "☐", done: "☒", doing: "◐", line: "─" }
const FRAMES = ASCII ? ["-", "\\", "|", "/"] : ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

const LOGO = [
  "  ███████╗ ██████╗ ██████╗ ██╗  ██╗██╗    ██╗██╗███████╗███████╗",
  "  ██╔════╝██╔═══██╗██╔══██╗██║ ██╔╝██║    ██║██║██╔════╝██╔════╝",
  "  █████╗  ██║   ██║██████╔╝█████╔╝ ██║ █╗ ██║██║███████╗█████╗  ",
  "  ██╔══╝  ██║   ██║██╔══██╗██╔═██╗ ██║███╗██║██║╚════██║██╔══╝  ",
  "  ██║     ╚██████╔╝██║  ██║██║  ██╗╚███╔███╔╝██║███████║███████╗",
  "  ╚═╝      ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝ ╚══╝╚══╝ ╚═╝╚══════╝╚══════╝",
]

function width() {
  return Math.max(40, Math.min(out.columns || 100, 160))
}

function strip(text) {
  return String(text).replace(/\x1b\[[0-9;]*m/g, "")
}

// The logo in a violet-to-mint gradient that sweeps once when it appears.
async function logo(animate) {
  if (!COLOR || ASCII || width() < 70) {
    out.write("\n  " + c.bold(c.accent("forkwise")) + "\n")
    return
  }
  const stops = [[139, 125, 255], [120, 190, 255], [94, 224, 138]]
  function paint(line, shift) {
    let text = ""
    const chars = Array.from(line)
    chars.forEach((ch, index) => {
      const t = Math.max(0, Math.min(1, index / chars.length + shift))
      const seg = t < 0.5 ? 0 : 1
      const local = seg === 0 ? t / 0.5 : (t - 0.5) / 0.5
      const a = stops[seg]
      const b = stops[seg + 1]
      const col = a.map((v, i) => Math.round(v + (b[i] - v) * local))
      text += ch === " " ? " " : "\x1b[38;2;" + col[0] + ";" + col[1] + ";" + col[2] + "m" + ch
    })
    return text + "\x1b[39m"
  }
  out.write("\n")
  if (!animate) {
    for (const line of LOGO) out.write(paint(line, 0) + "\n")
    return
  }
  out.write("\x1b[?25l")
  for (let frame = 0; frame <= 12; frame++) {
    const shift = -0.6 + frame * 0.05
    if (frame > 0) out.write("\x1b[" + LOGO.length + "A")
    for (const line of LOGO) out.write("\r\x1b[2K" + paint(line, shift) + "\n")
    await new Promise((resolve) => setTimeout(resolve, 28))
  }
  out.write("\x1b[?25h")
}

function box(lines, tint) {
  const inner = Math.min(width() - 4, Math.max(...lines.map((line) => strip(line).length)) + 2)
  const paint = tint || c.gray
  const top = paint("╭" + "─".repeat(inner) + "╮")
  const bottom = paint("╰" + "─".repeat(inner) + "╯")
  const body = lines.map((line) => paint("│") + " " + line + " ".repeat(Math.max(0, inner - 1 - strip(line).length)) + paint("│"))
  return [top].concat(body, [bottom]).join("\n")
}

// One live line at the bottom (spinner + text). Everything else is printed above it with log().
class Screen {
  constructor() {
    this.activity = ""
    this.shown = false
    this.frame = 0
    this.timer = null
    this.started = 0
    this.midLine = false
  }

  clearActivity() {
    if (this.shown && out.isTTY) out.write("\r\x1b[2K")
    this.shown = false
  }

  drawActivity() {
    if (!this.activity || !out.isTTY || this.midLine) return
    const seconds = Math.floor((Date.now() - this.started) / 1000)
    const text = c.accent(FRAMES[this.frame % FRAMES.length]) + " " + c.peach(this.activity) + c.gray(" (" + seconds + "s · esc to stop)")
    out.write("\r\x1b[2K" + text.slice(0, width() * 3))
    this.shown = true
  }

  setActivity(text) {
    if (text && !this.activity) this.started = Date.now()
    this.activity = text || ""
    if (!this.activity) {
      this.clearActivity()
      clearInterval(this.timer)
      this.timer = null
      return
    }
    if (!this.timer && out.isTTY) {
      this.timer = setInterval(() => {
        this.frame = this.frame + 1
        this.drawActivity()
      }, 90)
    }
    this.drawActivity()
  }

  // Writes text that may end mid-line (streamed answer text).
  write(text) {
    this.clearActivity()
    out.write(text)
    this.midLine = !String(text).endsWith("\n")
    if (!this.midLine) this.drawActivity()
  }

  log(text) {
    this.clearActivity()
    if (this.midLine) out.write("\n")
    this.midLine = false
    out.write(text + "\n")
    this.drawActivity()
  }

  stop() {
    this.setActivity("")
  }
}

// Markdown, one finished line at a time: headings, bold, inline code, lists, quotes and fenced code.
class Markdown {
  constructor() {
    this.fence = false
  }

  inline(text) {
    return text
      .replace(/`([^`]+)`/g, (_, inner) => c.cyan(inner))
      .replace(/\*\*([^*]+)\*\*/g, (_, inner) => c.bold(inner))
      .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, (_, before, inner) => before + c.italic(inner))
      .replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, (_, label, url) => c.under(label) + c.gray(" (" + url + ")"))
  }

  line(text) {
    if (/^\s*```/.test(text)) {
      this.fence = !this.fence
      return this.fence ? c.gray("  ┌" + (text.replace(/^\s*```/, "").trim() ? " " + text.replace(/^\s*```/, "").trim() : "")) : c.gray("  └")
    }
    if (this.fence) return c.gray("  │ ") + c.mint(text)
    const heading = text.match(/^(#{1,4})\s+(.*)$/)
    if (heading) return c.bold(heading[1].length <= 2 ? c.accent(heading[2]) : heading[2])
    const bullet = text.match(/^(\s*)[-*+]\s+(.*)$/)
    if (bullet) return bullet[1] + c.accent("•") + " " + this.inline(bullet[2])
    const numbered = text.match(/^(\s*)(\d+)[.)]\s+(.*)$/)
    if (numbered) return numbered[1] + c.accent(numbered[2] + ".") + " " + this.inline(numbered[3])
    if (/^>\s?/.test(text)) return c.gray("▍ ") + c.italic(this.inline(text.replace(/^>\s?/, "")))
    if (/^\s*([-*_])\1{2,}\s*$/.test(text)) return c.gray(G.line.repeat(Math.min(40, width() - 4)))
    return this.inline(text)
  }
}

function short(text, limit) {
  const clean = String(text || "").replace(/\s+/g, " ").trim()
  return clean.length > limit ? clean.slice(0, limit - 1) + "…" : clean
}

module.exports = { c, G, logo, box, Screen, Markdown, short, width, strip, COLOR }
