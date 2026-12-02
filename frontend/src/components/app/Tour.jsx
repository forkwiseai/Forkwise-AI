import { useCallback, useEffect, useLayoutEffect, useState } from "react"
import { useLocation } from "react-router-dom"
import { api } from "../../lib/api"
import { useStore } from "../../lib/store"

// A short first-run tour of the app: each step points at a real control and says what it does.
// Steps whose control is not on screen (a collapsed sidebar, a phone layout) are skipped, never shown floating.
const STEPS = [
  { target: ".fw-composer", title: "Say what you want", text: "Describe a site, an app, a fix or a question in any language. Forkwise plans it, writes the code, runs it and checks it before it says it is done." },
  { target: ".fw-mode", title: "Agent, Plan or Ask first", text: "Agent works on its own. Plan writes a plan for you to approve first. Ask first stops before every change. Shift+Tab switches." },
  { target: ".fw-model", title: "Pick the model", text: "Use a free model for everyday work and a stronger one for hard jobs. You can add your own keys in Settings → Providers." },
  { target: ".fw-cbtn-plus", title: "Files, skills and connectors", text: "Attach files and photos, turn on a skill such as Complete website, or connect GitHub and Google." },
  { target: ".fw-sb-nav", title: "Code, Design and more", text: "Code opens a coding workspace with a live preview. Design is for sites, screens and posters. Plugins and Automations add skills and scheduled tasks." },
  { target: ".fw-sb-top-actions", title: "Find anything", text: "Ctrl+K searches all your chats." },
]
const DONE_KEY = "fw-tour-done"
const PAD = 8

function visible(element) {
  if (!element) return false
  const box = element.getBoundingClientRect()
  const style = getComputedStyle(element)
  return box.width > 4 && box.height > 4 && style.visibility !== "hidden" && style.display !== "none" && box.bottom > 0 && box.top < window.innerHeight
}

function doneHere() {
  try { return localStorage.getItem(DONE_KEY) === "1" } catch (problem) { return true }
}

export function startTour() {
  try { localStorage.removeItem(DONE_KEY) } catch (problem) { /* storage blocked */ }
  window.dispatchEvent(new Event("fw-tour"))
}

export default function Tour() {
  const { user, setUser } = useStore()
  const location = useLocation()
  const [index, setIndex] = useState(-1)
  const [box, setBox] = useState(null)
  const steps = STEPS

  const seen = Boolean(user && user.settings && user.settings.tour_done) || doneHere()

  useEffect(() => {
    if (seen || location.pathname !== "/app") return undefined
    const timer = setTimeout(() => setIndex(0), 900)
    return () => clearTimeout(timer)
  }, [seen, location.pathname])

  useEffect(() => {
    function again() { setIndex(0) }
    window.addEventListener("fw-tour", again)
    return () => window.removeEventListener("fw-tour", again)
  }, [])

  const finish = useCallback(() => {
    setIndex(-1)
    try { localStorage.setItem(DONE_KEY, "1") } catch (problem) { /* storage blocked */ }
    api.post("/api/auth/settings", { settings: { tour_done: true } }).then((data) => { if (data && data.user) setUser(data.user) }).catch(() => {})
  }, [setUser])

  const measure = useCallback(() => {
    if (index < 0) return
    let at = index
    while (at < steps.length && !visible(document.querySelector(steps[at].target))) at = at + 1
    if (at >= steps.length) { finish(); return }
    if (at !== index) { setIndex(at); return }
    const rect = document.querySelector(steps[at].target).getBoundingClientRect()
    setBox({ top: rect.top - PAD, left: rect.left - PAD, width: rect.width + PAD * 2, height: rect.height + PAD * 2 })
  }, [index, steps, finish])

  useLayoutEffect(() => {
    measure()
    if (index < 0) return undefined
    window.addEventListener("resize", measure)
    window.addEventListener("scroll", measure, true)
    return () => { window.removeEventListener("resize", measure); window.removeEventListener("scroll", measure, true) }
  }, [index, measure])

  useEffect(() => {
    if (index < 0) return undefined
    function key(event) {
      if (event.key === "Escape") finish()
      if (event.key === "ArrowRight" || event.key === "Enter") setIndex((value) => value + 1)
      if (event.key === "ArrowLeft") setIndex((value) => Math.max(0, value - 1))
    }
    window.addEventListener("keydown", key)
    return () => window.removeEventListener("keydown", key)
  }, [index, finish])

  if (index < 0 || index >= steps.length || !box) return null
  const step = steps[index]
  const below = box.top + box.height + 190 < window.innerHeight
  const width = Math.min(320, window.innerWidth - 24)
  const left = Math.max(12, Math.min(box.left, window.innerWidth - width - 12))
  const top = below ? box.top + box.height + 12 : Math.max(12, box.top - 12)
  const shown = steps.filter((item) => visible(document.querySelector(item.target)))
  const position = steps.slice(0, index + 1).filter((item) => visible(document.querySelector(item.target))).length
  const last = !steps.slice(index + 1).some((item) => visible(document.querySelector(item.target)))

  return (
    <div className="fw-tour" role="dialog" aria-modal="true" aria-labelledby="fw-tour-title">
      <div className="fw-tour-hole" style={box} />
      <div className={"fw-tour-card" + (below ? "" : " is-above")} style={{ top, left, width }}>
        <div className="fw-tour-count">{position} / {shown.length}</div>
        <h3 id="fw-tour-title">{step.title}</h3>
        <p>{step.text}</p>
        <div className="fw-tour-actions">
          <button type="button" className="fw-tour-skip" onClick={finish}>Skip tour</button>
          {index > 0 && <button type="button" className="fw-tour-back" onClick={() => setIndex(index - 1)}>Back</button>}
          <button type="button" className="fw-tour-next" autoFocus onClick={() => (last ? finish() : setIndex(index + 1))}>{last ? "Start building" : "Next"}</button>
        </div>
      </div>
    </div>
  )
}
