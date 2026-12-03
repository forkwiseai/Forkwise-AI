// Settings and sign-in live in ~/.forkwise/cli.json, readable only by the person who signed in.
const fs = require("fs")
const os = require("os")
const path = require("path")

const DIR = process.env.FORKWISE_HOME || path.join(os.homedir(), ".forkwise")
const FILE = path.join(DIR, "cli.json")
const DEFAULT_SERVER = process.env.FORKWISE_SERVER || "https://api.forkwiseai.com"

function load() {
  try {
    const data = JSON.parse(fs.readFileSync(FILE, "utf8"))
    return Object.assign({ server: DEFAULT_SERVER, chats: {}, mode: "auto", model: "" }, data)
  } catch (problem) {
    return { server: DEFAULT_SERVER, chats: {}, mode: "auto", model: "" }
  }
}

function save(data) {
  fs.mkdirSync(DIR, { recursive: true, mode: 0o700 })
  const temp = FILE + ".tmp"
  fs.writeFileSync(temp, JSON.stringify(data, null, 2), { mode: 0o600 })
  fs.renameSync(temp, FILE)
  try {
    fs.chmodSync(FILE, 0o600)
  } catch (problem) {
    // Windows ignores modes; the file is in the user's own profile folder.
  }
}

module.exports = { load, save, FILE, DEFAULT_SERVER }
