import { useEffect, useRef, useState } from "react"
import { CheckCircle2, Chrome, Circle, Copy, Download, Globe, Loader2, MousePointer2, Search, ShieldCheck, Unplug } from "lucide-react"
import { useStore } from "../../../lib/store"
import { browserState, linkBrowser, unlinkBrowser } from "../../../lib/ownBrowser"

function turnedOff() {
  try {
    return sessionStorage.getItem("fw-browser-off") === "1"
  } catch (problem) {
    return false
  }
}

function downloadedBefore() {
  try {
    return localStorage.getItem("fw-ext-downloaded") === "1"
  } catch (problem) {
    return false
  }
}

export default function Browser() {
  const { toast } = useStore()
  const [state, setState] = useState(null)
  const [busy, setBusy] = useState(false)
  const [manual, setManual] = useState(false)
  const [downloaded, setDownloaded] = useState(downloadedBefore())
  const linking = useRef(false)
  const checking = useRef(false)

  function markDownloaded() {
    setDownloaded(true)
    setManual(true)
    try {
      localStorage.setItem("fw-ext-downloaded", "1")
    } catch (problem) {
      // storage blocked
    }
  }

  function copyAddress() {
    const text = "chrome://extensions"
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(() => toast("Copied. Paste it in a new tab.", "ok")).catch(() => toast("Type chrome://extensions in a new tab.", "info"))
    else toast("Type chrome://extensions in a new tab.", "info")
  }

  async function refresh() {
    if (checking.current) return
    checking.current = true
    try {
      await check()
    } finally {
      checking.current = false
    }
  }

  async function check() {
    const next = await browserState()
    setState(next)
    // Installed but not linked yet (for example right after Add to Chrome): link it now.
    if (next.extension && next.extension.installed && !next.extension.linked && !(next.server && next.server.connected) && !linking.current && !turnedOff()) {
      linking.current = true
      setBusy(true)
      try {
        await linkBrowser(next.ids)
        toast("Your browser is connected", "ok")
      } catch (problem) {
        toast(problem.message, "error")
      }
      setBusy(false)
      setState(await browserState())
      linking.current = false
    }
  }

  // While the extension is not found, look every 1.5 seconds, and at once when the user comes back to this tab
  // from chrome://extensions, so it connects the moment it is added.
  const installedNow = Boolean(state && state.extension && state.extension.installed)
  useEffect(() => {
    refresh()
    const timer = setInterval(refresh, installedNow ? 4000 : 1500)
    function wake() {
      if (document.visibilityState === "visible") refresh()
    }
    document.addEventListener("visibilitychange", wake)
    window.addEventListener("focus", wake)
    return () => {
      clearInterval(timer)
      document.removeEventListener("visibilitychange", wake)
      window.removeEventListener("focus", wake)
    }
  }, [installedNow])

  async function connect() {
    try {
      sessionStorage.removeItem("fw-browser-off")
    } catch (problem) {
      // storage blocked
    }
    setBusy(true)
    try {
      await linkBrowser(state ? state.ids : [])
      toast("Your browser is connected", "ok")
    } catch (problem) {
      toast(problem.message, "error")
    }
    setBusy(false)
    setState(await browserState())
  }

  async function disconnect() {
    setBusy(true)
    try {
      sessionStorage.setItem("fw-browser-off", "1")
    } catch (problem) {
      // storage blocked
    }
    await unlinkBrowser(state ? state.ids : [])
    setBusy(false)
    setState(await browserState())
  }

  const server = state && state.server
  const extension = state && state.extension
  const installed = Boolean(extension && extension.installed)
  const connected = Boolean(server && server.connected)
  const storeUrl = (server && server.store_url) || ""
  const isChromium = Boolean(window.chrome) && !/Firefox|FxiOS/.test(navigator.userAgent)
  const waiting = !installed && downloaded
  const steps = [
    { done: installed, title: "Add Forkwise for Chrome", text: storeUrl ? "One click. Works in Chrome, Edge, Brave and other Chromium browsers." : "Download it, then load it in chrome://extensions (steps below). Forkwise notices it as soon as it is added." },
    { done: connected, title: "It connects by itself", text: "Because you are signed in here. Nothing to copy or press." },
    { done: connected, title: "Ask in any chat", text: "For example: search flights to Istanbul next week, or open my Gmail and summarize unread emails." },
  ]
  const abilities = [
    { icon: Search, title: "Opens tabs and searches", text: "In its own tab group called Forkwise" },
    { icon: MousePointer2, title: "Reads, clicks and types", text: "On pages where you are signed in" },
    { icon: ShieldCheck, title: "Asks first", text: "Each new site needs your OK, and you can pause or stop it from the toolbar" },
  ]

  return (
    <div className="fw-settings-stack">
      <div className={"fw-settings-card fw-computer-hero" + (connected ? " fw-on" : "")}>
        <div className="fw-computer-hero-top">
          <span className="fw-computer-hero-icon"><Globe size={22} /></span>
          <div>
            <h3>{connected ? "Your browser is connected" : "Let Forkwise use your browser"}</h3>
            <p className="fw-muted fw-small">
              {connected
                ? "The agent can open tabs, search, read and click in " + (server.browser || "your browser") + ", in a tab group named Forkwise. It asks before each new site."
                : "The agent works in your own browser, signed in as you. Add it once; after that it only asks for permission when it wants to open a site."}
            </p>
          </div>
          <span className={"fw-status-pill" + (connected ? " fw-ok" : "")}><span className="fw-dot" />{connected ? "Connected" : busy || (installed && extension.linked) ? "Connecting…" : installed ? "Not connected" : "Not added"}</span>
        </div>
        <div className="fw-computer-actions">
          {!installed && storeUrl && <a className="fw-btn fw-btn-primary" href={storeUrl} target="_blank" rel="noreferrer"><Chrome size={15} />Add to Chrome</a>}
          {!installed && !storeUrl && <a className="fw-btn fw-btn-primary" href="/downloads/forkwise-for-chrome.zip" download onClick={markDownloaded}><Download size={15} />Download for Chrome</a>}
          {waiting && <span className="fw-muted fw-small fw-waiting"><Loader2 size={14} className="fw-spin" /> Waiting for the extension to be added…</span>}
          {installed && !connected && turnedOff() && <button type="button" className="fw-btn fw-btn-primary" onClick={connect} disabled={busy}><Globe size={15} />Connect again</button>}
          {connected && <button type="button" className="fw-btn fw-btn-ghost" onClick={disconnect} disabled={busy}><Unplug size={15} />Disconnect</button>}
        </div>
        <ol className="fw-computer-steps">
          {steps.map((step, index) => (
            <li key={index} className={step.done ? "fw-done" : ""}>
              <span className="fw-step-mark">{step.done ? <CheckCircle2 size={17} /> : <Circle size={17} />}</span>
              <div><strong>{step.title}</strong><span className="fw-muted fw-small">{step.text}</span></div>
            </li>
          ))}
        </ol>
        {!isChromium && <p className="fw-muted fw-small">Open Forkwise in Chrome, Edge or Brave to use this. Other browsers cannot run it.</p>}
      </div>

      {!installed && !storeUrl && (manual || downloaded) && (
        <div className="fw-settings-card">
          <h3><Chrome size={16} /> Add it in three steps (until it is in the Chrome Web Store)</h3>
          <ol className="fw-browser-install">
            <li className={downloaded ? "fw-done" : ""}>Download <a href="/downloads/forkwise-for-chrome.zip" download onClick={markDownloaded}>forkwise-for-chrome.zip</a> and unzip it. {downloaded && <b>Done</b>}</li>
            <li>Open <code>chrome://extensions</code> <button type="button" className="fw-btn fw-btn-ghost fw-btn-sm" onClick={copyAddress}><Copy size={13} />Copy address</button> and turn on <b>Developer mode</b> (top right).</li>
            <li>Press <b>Load unpacked</b> and choose the unzipped <b>forkwise-for-chrome</b> folder. Then come back to this tab: it connects by itself.</li>
          </ol>
          {waiting && <p className="fw-muted fw-small fw-waiting"><Loader2 size={14} className="fw-spin" /> Checking every second. Nothing to press here.</p>}
        </div>
      )}

      <div className="fw-settings-card">
        <h3>What it can do</h3>
        <div className="fw-browser-abilities">
          {abilities.map((item) => {
            const Icon = item.icon
            return (
              <div key={item.title} className="fw-browser-ability">
                <Icon size={18} />
                <div><strong>{item.title}</strong><span className="fw-muted fw-small">{item.text}</span></div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
