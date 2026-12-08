/* Forkwise Motion props: things characters hold and things that stand in a scene.

   hero.hold("flag", { color: "#e63946", text: "1st" })      in a hand, moves with the arm
   FW.prop("#world", "trophy", { x: 900, y: 820, size: 160 }) standing in the scene

   Each prop is drawn by FW.props[name](group, size, options) around (0, 0): a held prop at the hand, a standing
   prop at its base. Add your own: FW.props.robotArm = (g, size, o) => { ... }. Everything animated is a pure
   function of time, like the rest of the engine. */
(function () {
  const FW = window.FW
  const NS = "http://www.w3.org/2000/svg"
  function node(tag, attrs, parent) {
    const el = document.createElementNS(NS, tag)
    for (const key in attrs) el.setAttribute(key, attrs[key])
    if (parent) parent.appendChild(el)
    return el
  }
  function shade(hex, amount) {
    const m = String(hex || "#888").replace("#", "")
    const full = m.length === 3 ? m.split("").map((c) => c + c).join("") : m.slice(0, 6)
    const n = parseInt(full, 16)
    const f = (v) => Math.round(Math.max(0, Math.min(255, amount < 0 ? v * (1 + amount) : v + (255 - v) * amount)))
    return "#" + ((1 << 24) + (f((n >> 16) & 255) << 16) + (f((n >> 8) & 255) << 8) + f(n & 255)).toString(16).slice(1)
  }
  let seed = 0

  const P = {}
  FW.props = P

  P.flag = (g, size, o = {}) => {
    // gripped a third of the way up: the pole runs below the hand too
    const pole = size * 1.25
    const w = size * 1.05, h = size * 0.68
    const color = o.color || "#e63946"
    node("line", { x1: 0, y1: size * 0.55, x2: 0, y2: -pole, stroke: o.pole || "#8a6a4a", "stroke-width": size * 0.06, "stroke-linecap": "round" }, g)
    node("circle", { cx: 0, cy: -pole - size * 0.04, r: size * 0.06, fill: "#f4c430" }, g)
    const cloth = node("path", { fill: color, stroke: shade(color, -0.25), "stroke-width": 2 }, g)
    const stripe = o.stripe ? node("path", { fill: o.stripe, opacity: 0.95 }, g) : null
    const label = o.text ? node("text", { "font-size": h * 0.38, "font-weight": 800, fill: o.textColor || "#fff", "text-anchor": "middle", "font-family": "Inter,Vazirmatn,sans-serif" }, g) : null
    if (label) label.textContent = o.text
    const id = seed++
    FW.onFrame((t) => {
      const pts = []
      for (let i = 0; i <= 12; i++) {
        const u = i / 12
        const wave = Math.sin(t * 6 + u * 5 + id) * h * 0.09 * u
        pts.push([u * w, -pole + wave])
      }
      const top = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ")
      const bottom = pts.slice().reverse().map((p) => "L" + p[0].toFixed(1) + " " + (p[1] + h).toFixed(1)).join(" ")
      cloth.setAttribute("d", top + " " + bottom + " Z")
      if (stripe) stripe.setAttribute("d", pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + (p[1] + h * 0.36).toFixed(1)).join(" ") + " " + pts.slice().reverse().map((p) => "L" + p[0].toFixed(1) + " " + (p[1] + h * 0.64).toFixed(1)).join(" ") + " Z")
      if (label) { const mid = pts[6]; label.setAttribute("x", mid[0].toFixed(1)); label.setAttribute("y", (mid[1] + h * 0.62).toFixed(1)) }
    })
  }
  P.sign = (g, size, o = {}) => {
    node("line", { x1: 0, y1: size * 0.2, x2: 0, y2: -size * 1.1, stroke: "#8a6a4a", "stroke-width": size * 0.06, "stroke-linecap": "round" }, g)
    node("rect", { x: -size * 0.6, y: -size * 1.55, width: size * 1.2, height: size * 0.62, rx: size * 0.05, fill: o.color || "#fff", stroke: "#2b2b33", "stroke-width": 4 }, g)
    const t = node("text", { x: 0, y: -size * 1.13, "font-size": size * 0.22, "font-weight": 800, fill: o.textColor || "#1d1d24", "text-anchor": "middle", "font-family": "Inter,Vazirmatn,sans-serif" }, g)
    t.textContent = o.text || "YES"
  }
  P.phone = (g, size, o = {}) => {
    node("rect", { x: -size * 0.16, y: -size * 0.62, width: size * 0.32, height: size * 0.6, rx: size * 0.05, fill: o.color || "#1d1d24" }, g)
    node("rect", { x: -size * 0.13, y: -size * 0.58, width: size * 0.26, height: size * 0.5, rx: size * 0.03, fill: o.screen || "#5ab0ff" }, g)
  }
  P.trophy = (g, size, o = {}) => {
    const gold = o.color || "#f4c430"
    node("path", { d: "M " + -size * 0.32 + " " + -size * 1.0 + " L " + size * 0.32 + " " + -size * 1.0 + " Q " + size * 0.3 + " " + -size * 0.5 + " 0 " + -size * 0.42 + " Q " + -size * 0.3 + " " + -size * 0.5 + " " + -size * 0.32 + " " + -size * 1.0 + " Z", fill: gold, stroke: shade(gold, -0.3), "stroke-width": 3 }, g)
    for (const side of [-1, 1]) node("path", { d: "M " + side * size * 0.3 + " " + -size * 0.92 + " q " + side * size * 0.22 + " " + size * 0.02 + " " + side * size * 0.12 + " " + size * 0.25 + " q " + -side * size * 0.06 + " " + size * 0.1 + " " + -side * size * 0.16 + " " + size * 0.06, fill: "none", stroke: gold, "stroke-width": size * 0.05 }, g)
    node("rect", { x: -size * 0.06, y: -size * 0.43, width: size * 0.12, height: size * 0.22, fill: shade(gold, -0.15) }, g)
    node("rect", { x: -size * 0.24, y: -size * 0.22, width: size * 0.48, height: size * 0.14, rx: 4, fill: o.base || "#3b2f2f" }, g)
  }
  P.briefcase = (g, size, o = {}) => {
    node("rect", { x: -size * 0.42, y: size * 0.08, width: size * 0.84, height: size * 0.56, rx: size * 0.06, fill: o.color || "#6b4226" }, g)
    node("path", { d: "M " + -size * 0.14 + " " + size * 0.08 + " v " + -size * 0.1 + " h " + size * 0.28 + " v " + size * 0.1, fill: "none", stroke: "#3b2416", "stroke-width": size * 0.05 }, g)
  }
  P.coffee = (g, size, o = {}) => {
    node("path", { d: "M " + -size * 0.18 + " " + -size * 0.45 + " L " + size * 0.18 + " " + -size * 0.45 + " L " + size * 0.14 + " 0 L " + -size * 0.14 + " 0 Z", fill: o.color || "#f6f1ea", stroke: "#b9a58f", "stroke-width": 2 }, g)
    node("rect", { x: -size * 0.2, y: -size * 0.52, width: size * 0.4, height: size * 0.08, rx: 3, fill: "#6b4226" }, g)
  }
  P.balloon = (g, size, o = {}) => {
    const string = node("path", { fill: "none", stroke: "#555", "stroke-width": 2 }, g)
    const ball = node("ellipse", { rx: size * 0.36, ry: size * 0.44, fill: o.color || "#ff4d6d" }, g)
    const id = seed++
    FW.onFrame((t) => {
      const sway = Math.sin(t * 1.6 + id) * size * 0.12
      ball.setAttribute("cx", sway.toFixed(1)); ball.setAttribute("cy", (-size * 2.7).toFixed(1))
      string.setAttribute("d", "M 0 0 Q " + (sway * 0.3).toFixed(1) + " " + (-size * 1.2) + " " + sway.toFixed(1) + " " + (-size * 2.26).toFixed(1))
    })
  }
  P.torch = (g, size, o = {}) => {
    node("rect", { x: -size * 0.05, y: -size * 0.9, width: size * 0.1, height: size * 1.0, rx: 4, fill: "#6b4226" }, g)
    const flame = node("path", { fill: "#ff9f1c" }, g)
    const core = node("path", { fill: "#ffe066" }, g)
    const id = seed++
    FW.onFrame((t) => {
      const f = 1 + Math.sin(t * 17 + id) * 0.08 + Math.sin(t * 23) * 0.05
      const tip = -size * (1.45 * f)
      flame.setAttribute("d", "M " + -size * 0.17 + " " + -size * 0.88 + " Q " + -size * 0.2 + " " + (tip * 0.75) + " 0 " + tip + " Q " + size * 0.2 + " " + (tip * 0.75) + " " + size * 0.17 + " " + -size * 0.88 + " Z")
      core.setAttribute("d", "M " + -size * 0.08 + " " + -size * 0.9 + " Q 0 " + (tip * 0.8) + " " + size * 0.08 + " " + -size * 0.9 + " Z")
    })
  }
  P.sword = (g, size, o = {}) => {
    node("rect", { x: -size * 0.035, y: -size * 1.45, width: size * 0.07, height: size * 1.2, fill: o.color || "#cfd8dc" }, g)
    node("rect", { x: -size * 0.2, y: -size * 0.28, width: size * 0.4, height: size * 0.06, rx: 3, fill: "#c9a227" }, g)
    node("rect", { x: -size * 0.04, y: -size * 0.22, width: size * 0.08, height: size * 0.24, fill: "#5b3a29" }, g)
  }
  P.book = (g, size, o = {}) => {
    node("rect", { x: -size * 0.32, y: -size * 0.5, width: size * 0.64, height: size * 0.44, rx: 4, fill: o.color || "#2a9d8f" }, g)
    node("line", { x1: 0, y1: -size * 0.5, x2: 0, y2: -size * 0.06, stroke: "#fff", "stroke-width": 3 }, g)
  }
  P.money = (g, size, o = {}) => {
    for (let i = 0; i < 3; i++) node("rect", { x: -size * 0.32 + i * 4, y: -size * 0.3 - i * 6, width: size * 0.64, height: size * 0.3, rx: 3, fill: i % 2 ? "#52b788" : "#40916c", stroke: "#1b4332", "stroke-width": 2 }, g)
    const t = node("text", { x: 4 * 2, y: -size * 0.1 - 12, "font-size": size * 0.18, "font-weight": 800, fill: "#d8f3dc", "text-anchor": "middle", "font-family": "Inter,sans-serif" }, g)
    t.textContent = o.text || "$"
  }
  P.microphone = (g, size) => {
    node("rect", { x: -size * 0.05, y: -size * 0.55, width: size * 0.1, height: size * 0.6, rx: 4, fill: "#2b2b33" }, g)
    node("circle", { cx: 0, cy: -size * 0.62, r: size * 0.13, fill: "#9aa3ad" }, g)
  }

  /** FW.prop(parent, name, { x, y, size, ... }): a prop standing in the scene (its base at x, y). */
  FW.prop = function (parent, name, o = {}) {
    const host = typeof parent === "string" ? document.querySelector(parent) : parent
    const svg = node("svg", { viewBox: "0 0 " + FW.width + " " + FW.height, width: "100%", height: "100%", style: "position:absolute;inset:0;overflow:visible;pointer-events:none" })
    host.appendChild(svg)
    const g = node("g", { transform: "translate(" + (o.x || FW.width / 2) + " " + (o.y || FW.height * 0.85) + ")" }, svg)
    ;(typeof name === "function" ? name : P[name] || P.sign)(g, o.size || 120, o)
    return g
  }
})()
