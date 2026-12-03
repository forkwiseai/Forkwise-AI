const test = require("node:test")
const assert = require("node:assert")
const fs = require("fs")
const os = require("os")
const path = require("path")
const { Device, socketUrl, samePath } = require("../src/device")
const { Markdown, strip } = require("../src/ui")

function fakeDevice(root) {
  const sent = []
  const device = new Device({ server: "https://api.example.com", token: "t", root, version: "test" })
  device.reply = (data) => sent.push(data)
  return { device, sent }
}

test("socket address follows the server", () => {
  assert.strictEqual(socketUrl("https://api.forkwiseai.com/"), "wss://api.forkwiseai.com/api/ws/desktop")
  assert.strictEqual(socketUrl("http://127.0.0.1:5000"), "ws://127.0.0.1:5000/api/ws/desktop")
})

test("works only inside its own folder", async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "fw-cli-"))
  const { device, sent } = fakeDevice(root)
  await device.handle({ id: 1, action: "fs_write", root, path: "a.txt", content: "hi" })
  assert.ok(sent[0].ok, sent[0].text)
  assert.strictEqual(fs.readFileSync(path.join(root, "a.txt"), "utf8"), "hi")
  await device.handle({ id: 2, action: "fs_read", root: os.tmpdir(), path: "a.txt" })
  assert.strictEqual(sent[1].ok, false)
  await device.handle({ id: 3, action: "fs_write", root, path: "../escape.txt", content: "x" })
  assert.strictEqual(sent[2].ok, false)
  await device.handle({ id: 4, action: "screenshot", root })
  assert.strictEqual(sent[3].ok, false)
  await device.handle({ id: 5, action: "shell", root, command: "echo forkwise" })
  const output = sent.filter((item) => item.id === 5)
  assert.ok(output.some((item) => /forkwise/.test(item.text || "")))
  assert.ok(samePath(root + path.sep, root))
})

test("markdown lines are styled and fences tracked", () => {
  const md = new Markdown()
  assert.strictEqual(strip(md.line("## Title")), "Title")
  assert.strictEqual(strip(md.line("- item")), "• item")
  assert.strictEqual(strip(md.line("```js")), "  ┌ js")
  assert.strictEqual(strip(md.line("const a = 1")), "  │ const a = 1")
  assert.strictEqual(strip(md.line("```")), "  └")
})
