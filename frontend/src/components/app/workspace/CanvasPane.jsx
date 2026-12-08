import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react"
import { Download, ExternalLink, Hand, Maximize, Minus, Monitor, MessageSquarePlus, MousePointer2, Plus, RotateCw, Send, Shuffle, Smartphone, Tablet, X } from "lucide-react"
import { api, API } from "../../../lib/api"
import { LogoMark } from "../../ui/Logo"

// The design canvas: every screen of a design session laid out as artboards, at desktop, tablet and phone size side by side.
// Move pans and zooms, Interact clicks inside the designs, Comment pins a note on a spot and sends it to the agent.
const DEVICES = [
  { key: "desktop", label: "Desktop", icon: Monitor, width: 1440, height: 900 },
  { key: "tablet", label: "Tablet", icon: Tablet, width: 820, height: 1180 },
  { key: "phone", label: "Phone", icon: Smartphone, width: 390, height: 844 },
]
const GAP_X = 96
const GAP_Y = 180
const LABEL = 40
const MIN_ZOOM = 0.04
const MAX_ZOOM = 2
const DEVICE_KEY = "fw-canvas-devices"

function readDevices() {
  try {
    const list = JSON.parse(localStorage.getItem(DEVICE_KEY) || "null")
    if (Array.isArray(list) && list.length) return list.filter((key) => DEVICES.some((item) => item.key === key))
  } catch (problem) {
    return ["desktop", "phone"]
  }
  return ["desktop", "phone"]
}

function clamp(value, low, high) {
  return Math.min(high, Math.max(low, value))
}

function layout(designs, devices) {
  const shown = DEVICES.filter((item) => devices.includes(item.key))
  const boards = []
  let y = 0
  for (const design of designs) {
    let x = 0
    let tallest = 0
    for (const device of shown) {
      boards.push({ id: design.path + "|" + device.key, design, device, x, y: y + LABEL, w: device.width, h: device.height })
      x = x + device.width + GAP_X
      tallest = Math.max(tallest, device.height)
    }
    y = y + LABEL + tallest + GAP_Y
  }
  return boards
}

function bounds(boards) {
  if (!boards.length) return null
  let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity
  for (const board of boards) {
    left = Math.min(left, board.x)
    top = Math.min(top, board.y - LABEL)
    right = Math.max(right, board.x + board.w)
    bottom = Math.max(bottom, board.y + board.h)
  }
  return { left, top, right, bottom }
}

// What the user pointed at, in words the agent can find in the file: tag, id, classes and a little text.
function describe(frame, x, y) {
  try {
    const doc = frame && frame.contentDocument
    if (!doc) return ""
    let node = doc.elementFromPoint(x, y)
    if (!node) return ""
    if (node.closest) node = node.closest("button, a, h1, h2, h3, h4, p, li, img, input, label, section, header, footer, nav, [class]") || node
    let text = node.tagName.toLowerCase()
    if (node.id) text = text + "#" + node.id
    const classes = typeof node.className === "string" ? node.className.trim().split(/\s+/).filter(Boolean).slice(0, 3) : []
    if (classes.length) text = text + "." + classes.join(".")
    const words = (node.innerText || node.getAttribute("alt") || node.getAttribute("placeholder") || "").trim().replace(/\s+/g, " ")
    if (words) text = text + " \"" + words.slice(0, 60) + (words.length > 60 ? "…" : "") + "\""
    return text
  } catch (problem) {
    return ""
  }
}

export default function CanvasPane({ wid, refreshKey, running, onSend }) {
  const [designs, setDesigns] = useState(null)
  const [error, setError] = useState("")
  const [devices, setDevices] = useState(readDevices)
  const [tool, setTool] = useState("move")
  const [view, setView] = useState({ x: 40, y: 40, scale: 0.2 })
  const [size, setSize] = useState({ w: 800, h: 600 })
  const [pins, setPins] = useState([])
  const [draft, setDraft] = useState(null)
  const [note, setNote] = useState("")
  const [panning, setPanning] = useState(false)
  const [spaceHeld, setSpaceHeld] = useState(false)
  const box = useRef(null)
  const frames = useRef({})
  const fitted = useRef(false)
  const drag = useRef(null)

  const load = useCallback(() => {
    if (!wid) return
    api.get("/api/ws/" + wid + "/canvas").then((data) => {
      setDesigns(data.designs || [])
      setError("")
    }).catch((problem) => setError(problem.message))
  }, [wid])

  useEffect(() => { load() }, [load, refreshKey])
  useEffect(() => {
    if (!running) return undefined
    const timer = setInterval(load, 4000)
    return () => clearInterval(timer)
  }, [running, load])

  useLayoutEffect(() => {
    const node = box.current
    if (!node) return undefined
    const observer = new ResizeObserver(() => setSize({ w: node.clientWidth, h: node.clientHeight }))
    observer.observe(node)
    setSize({ w: node.clientWidth, h: node.clientHeight })
    return () => observer.disconnect()
  }, [designs === null])

  const boards = useMemo(() => layout(designs || [], devices), [designs, devices])

  const fit = useCallback(() => {
    const area = bounds(boards)
    if (!area || size.w < 50) return
    const pad = 48
    const scale = clamp(Math.min((size.w - pad * 2) / (area.right - area.left), (size.h - pad * 2) / (area.bottom - area.top)), MIN_ZOOM, 1)
    setView({ scale, x: pad - area.left * scale + Math.max(0, (size.w - pad * 2 - (area.right - area.left) * scale) / 2), y: pad - area.top * scale })
  }, [boards, size])

  useEffect(() => {
    if (!fitted.current && boards.length && size.w > 50) {
      fitted.current = true
      fit()
    }
  }, [boards, size, fit])

  useEffect(() => {
    function down(event) {
      if (event.code === "Space" && !/input|textarea/i.test(event.target.tagName)) { setSpaceHeld(true); event.preventDefault() }
    }
    function up(event) { if (event.code === "Space") setSpaceHeld(false) }
    window.addEventListener("keydown", down)
    window.addEventListener("keyup", up)
    return () => { window.removeEventListener("keydown", down); window.removeEventListener("keyup", up) }
  }, [])

  function toggleDevice(key) {
    const next = devices.includes(key) ? devices.filter((item) => item !== key) : DEVICES.map((item) => item.key).filter((item) => item === key || devices.includes(item))
    if (!next.length) return
    setDevices(next)
    fitted.current = false
    try { localStorage.setItem(DEVICE_KEY, JSON.stringify(next)) } catch (problem) { /* storage blocked */ }
  }

  function zoomAt(factor, cx, cy) {
    setView((current) => {
      const scale = clamp(current.scale * factor, MIN_ZOOM, MAX_ZOOM)
      const ratio = scale / current.scale
      return { scale, x: cx - (cx - current.x) * ratio, y: cy - (cy - current.y) * ratio }
    })
  }

  function onWheel(event) {
    const rect = box.current.getBoundingClientRect()
    if (event.ctrlKey || event.metaKey) {
      zoomAt(Math.exp(-event.deltaY * 0.0022), event.clientX - rect.left, event.clientY - rect.top)
    } else {
      setView((current) => ({ ...current, x: current.x - event.deltaX, y: current.y - event.deltaY }))
    }
  }

  useEffect(() => {
    const node = box.current
    if (!node) return undefined
    const stop = (event) => event.preventDefault()
    node.addEventListener("wheel", stop, { passive: false })
    return () => node.removeEventListener("wheel", stop)
  }, [designs === null])

  function toWorld(event) {
    const rect = box.current.getBoundingClientRect()
    return { x: (event.clientX - rect.left - view.x) / view.scale, y: (event.clientY - rect.top - view.y) / view.scale }
  }

  function pointerDown(event) {
    if (event.button !== 0 && event.button !== 1) return
    const panMode = tool === "move" || spaceHeld || event.button === 1
    if (panMode) {
      drag.current = { x: event.clientX, y: event.clientY, vx: view.x, vy: view.y }
      setPanning(true)
      event.currentTarget.setPointerCapture(event.pointerId)
      return
    }
    if (tool === "comment") {
      event.preventDefault()
      const point = toWorld(event)
      const board = boards.find((item) => point.x >= item.x && point.x <= item.x + item.w && point.y >= item.y && point.y <= item.y + item.h)
      if (!board) { setDraft(null); return }
      const lx = point.x - board.x
      const ly = point.y - board.y
      const frame = frames.current[board.id]
      let scrollY = 0
      try { scrollY = frame.contentWindow.scrollY || 0 } catch (problem) { scrollY = 0 }
      setDraft({ board, lx, ly, element: describe(frame, lx, ly), scrollY })
      setNote("")
    }
  }

  function pointerMove(event) {
    if (!drag.current) return
    setView((current) => ({ ...current, x: drag.current.vx + event.clientX - drag.current.x, y: drag.current.vy + event.clientY - drag.current.y }))
  }

  function pointerUp() {
    drag.current = null
    setPanning(false)
  }

  function sendNote(event) {
    if (event) event.preventDefault()
    const text = note.trim()
    if (!draft || !text || !onSend) return
    const where = draft.element ? draft.element : "the spot " + Math.round(draft.lx) + "px from the left, " + Math.round(draft.ly + draft.scrollY) + "px from the top"
    onSend("[Canvas comment] In " + draft.board.design.path + " on " + draft.board.device.label.toLowerCase() + " (" + draft.board.w + "px wide), at " + where + ": " + text + "\nChange only that, in that file, and keep everything else as it is.")
    setPins((list) => [...list, { id: Date.now(), board: draft.board.id, lx: draft.lx, ly: draft.ly, text }])
    setDraft(null)
    setNote("")
  }

  function variations(design) {
    if (!onSend) return
    const base = design.path.replace(/\.html?$/i, "")
    onSend("Make two more distinct design directions of " + design.path + " as " + base + "-b.html and " + base + "-c.html in the same folder: different layout, type pairing and colour, the same content and purpose. Keep " + design.path + " as it is, so I can compare all three on the canvas.")
  }

  const visible = useMemo(() => {
    const left = -view.x / view.scale
    const top = -view.y / view.scale
    const right = left + size.w / view.scale
    const bottom = top + size.h / view.scale
    const margin = 400
    const set = new Set()
    for (const board of boards) {
      if (board.x + board.w > left - margin && board.x < right + margin && board.y + board.h > top - margin && board.y < bottom + margin) set.add(board.id)
    }
    return set
  }, [boards, view, size])

  if (designs === null && !error) return <div className="fw-canvas-empty"><span className="fw-spinner" /></div>

  if (error || designs.length === 0) {
    return (
      <div className="fw-canvas-empty">
        <LogoMark size={52} plain />
        <h3>{error ? "The canvas could not load" : "No screens yet"}</h3>
        <p className="fw-muted">{error || "Every screen Forkwise designs appears here as an artboard, at desktop, tablet and phone size side by side. Pin a comment on any spot to change it."}</p>
        {!error && onSend && !running && (
          <div className="fw-canvas-starts">
            <button type="button" onClick={() => onSend("Design a landing page for my product with three different directions, each as its own file in designs/. Ask me what the product is first.")}>A landing page, three directions</button>
            <button type="button" onClick={() => onSend("Design the main screens of a mobile app (sign in, home, detail, settings), each as its own file in designs/, with one consistent style. Ask me what the app does first.")}>Screens for an app</button>
            <button type="button" onClick={() => onSend("Design a poster as designs/poster.html at A3 proportions, bold and print ready. Ask me what it is for first.")}>A poster</button>
          </div>
        )}
        {error && <button type="button" className="fw-btn fw-btn-ghost" onClick={load}><RotateCw size={14} />Try again</button>}
      </div>
    )
  }

  const tools = [
    { key: "move", icon: Hand, label: "Move (pan and zoom)" },
    { key: "interact", icon: MousePointer2, label: "Interact with the designs" },
    { key: "comment", icon: MessageSquarePlus, label: "Comment on a spot" },
  ]
  const cursor = panning ? "grabbing" : tool === "move" || spaceHeld ? "grab" : tool === "comment" ? "crosshair" : "default"
  const overlay = tool !== "interact" || spaceHeld || panning

  return (
    <div className="fw-canvas">
      <div className="fw-canvas-bar">
        <div className="fw-canvas-group" role="toolbar" aria-label="Canvas tools">
          {tools.map((item) => {
            const Icon = item.icon
            return <button key={item.key} type="button" className={"fw-canvas-tool" + (tool === item.key ? " is-on" : "")} title={item.label} aria-pressed={tool === item.key} onClick={() => { setTool(item.key); setDraft(null) }}><Icon size={15} /></button>
          })}
        </div>
        <div className="fw-canvas-group">
          {DEVICES.map((item) => {
            const Icon = item.icon
            const on = devices.includes(item.key)
            return <button key={item.key} type="button" className={"fw-canvas-tool" + (on ? " is-on" : "")} title={item.label + " " + item.width + "px"} aria-pressed={on} onClick={() => toggleDevice(item.key)}><Icon size={15} /></button>
          })}
        </div>
        <span className="fw-canvas-count">{designs.length} screen{designs.length === 1 ? "" : "s"}</span>
        <div className="fw-canvas-group fw-canvas-zoom">
          <button type="button" className="fw-canvas-tool" title="Zoom out" onClick={() => zoomAt(1 / 1.25, size.w / 2, size.h / 2)}><Minus size={14} /></button>
          <button type="button" className="fw-canvas-pct" title="Zoom to 100%" onClick={() => zoomAt(1 / view.scale, size.w / 2, size.h / 2)}>{Math.round(view.scale * 100)}%</button>
          <button type="button" className="fw-canvas-tool" title="Zoom in" onClick={() => zoomAt(1.25, size.w / 2, size.h / 2)}><Plus size={14} /></button>
          <button type="button" className="fw-canvas-tool" title="Fit everything" onClick={fit}><Maximize size={14} /></button>
          <button type="button" className="fw-canvas-tool" title="Reload the designs" onClick={() => { load(); setPins([]) }}><RotateCw size={14} /></button>
        </div>
      </div>
      <div className="fw-canvas-stage" ref={box} onWheel={onWheel}>
        <div className="fw-canvas-world" style={{ transform: "translate(" + view.x + "px," + view.y + "px) scale(" + view.scale + ")" }}>
          {boards.map((board) => (
            <div key={board.id} className="fw-artboard" style={{ left: board.x, top: board.y, width: board.w, height: board.h }}>
              {visible.has(board.id)
                ? <iframe ref={(node) => { if (node) frames.current[board.id] = node; else delete frames.current[board.id] }} key={board.design.url + board.design.modified} title={board.design.path + " " + board.device.label} src={board.design.url + (board.design.url.includes("?") ? "&" : "?") + "v=" + board.design.modified} sandbox="allow-scripts allow-forms allow-same-origin allow-popups allow-modals" loading="lazy" />
                : <div className="fw-artboard-sleep" />}
              {pins.filter((pin) => pin.board === board.id).map((pin) => (
                <span key={pin.id} className="fw-canvas-pin is-sent" style={{ left: pin.lx, top: pin.ly, transform: "translate(-50%, -100%) scale(" + 1 / view.scale + ")" }} title={pin.text}><MessageSquarePlus size={13} /></span>
              ))}
            </div>
          ))}
        </div>
        {overlay && <div className="fw-canvas-catch" style={{ cursor }} onPointerDown={pointerDown} onPointerMove={pointerMove} onPointerUp={pointerUp} onPointerCancel={pointerUp} />}
        {boards.map((board) => {
          const left = view.x + board.x * view.scale
          const top = view.y + board.y * view.scale - 26
          const width = board.w * view.scale
          if (top < -30 || top > size.h || left > size.w || left + width < 0) return null
          const first = boards.find((item) => item.design.path === board.design.path) === board
          const design = board.design
          return (
            <div key={board.id} className="fw-artboard-head" style={{ left, top, width: first ? Math.max(width, 160) : width }}>
              {first && <strong dir="auto" title={design.path}>{design.title || design.path}</strong>}
              <span>{board.device.label} {board.w}</span>
              {first && width > 200 && (
                <span className="fw-canvas-actions">
                  <a className="fw-canvas-act" href={design.url} target="_blank" rel="noreferrer" title="Open in a new tab"><ExternalLink size={12} /></a>
                  <a className="fw-canvas-act" href={API + "/api/ws/" + wid + "/raw?download=1&path=" + encodeURIComponent(design.path)} title="Download the file"><Download size={12} /></a>
                  {onSend && !running && <button type="button" className="fw-canvas-act" title="Two more directions of this screen" onClick={() => variations(design)}><Shuffle size={12} /><span>Directions</span></button>}
                </span>
              )}
            </div>
          )
        })}
        {draft && (
          <form className="fw-canvas-note" onSubmit={sendNote} style={{ left: clamp(view.x + (draft.board.x + draft.lx) * view.scale, 8, size.w - 290), top: clamp(view.y + (draft.board.y + draft.ly) * view.scale + 10, 8, size.h - 140) }} onPointerDown={(event) => event.stopPropagation()}>
            <div className="fw-canvas-note-head">
              <span>{draft.element || draft.board.design.path}</span>
              <button type="button" className="fw-iconbtn fw-iconbtn-sm" aria-label="Cancel" onClick={() => setDraft(null)}><X size={13} /></button>
            </div>
            <textarea autoFocus dir="auto" rows={2} value={note} placeholder={running ? "Forkwise is working. Wait for it to finish." : "What should change here?"} onChange={(event) => setNote(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) sendNote(event); if (event.key === "Escape") setDraft(null) }} />
            <button type="submit" className="fw-btn fw-btn-primary fw-btn-sm" disabled={!note.trim() || running || !onSend}><Send size={13} />Send to Forkwise</button>
          </form>
        )}
        {draft && <span className="fw-canvas-pin" style={{ left: view.x + (draft.board.x + draft.lx) * view.scale, top: view.y + (draft.board.y + draft.ly) * view.scale, transform: "translate(-50%, -100%)" }}><MessageSquarePlus size={13} /></span>}
        <div className="fw-canvas-hint">{tool === "comment" ? "Click a spot on any screen to comment on it" : tool === "interact" ? "Click and scroll inside the designs. Hold Space to move" : "Drag to move. Ctrl + scroll to zoom"}</div>
      </div>
    </div>
  )
}
