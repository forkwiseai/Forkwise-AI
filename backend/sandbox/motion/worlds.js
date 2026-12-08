/* Forkwise Motion worlds: more places to set a story, and whole sets in one call.

   FW.city(layer, { y, time, density, color, lit })        skyline with lit windows that come on at night
   FW.mountains(layer, { y, color, snow, seed, height })     a range with snow caps (stack two for depth)
   FW.ocean(layer, { y, color, waves })                     moving waves and a glint
   FW.desert(layer, { y, color, seed })                     dunes
   FW.space(layer, { planets, nebula })                     stars, a nebula glow and planets
   FW.road(layer, { y, color, dashes, speed })              a road whose lines run past
   FW.office(layer, { wall, desk, screen })                 a wall, a window, a desk with a glowing screen
   FW.rain(layer, { amount, angle }) / FW.snow(layer, { amount })   weather over everything
   FW.spotlight(layer, { x, color })                         a stage spotlight
   FW.setting(stage, "sunset-hills" | "day-meadow" | "night-city" | "city-day" | "ocean" | "space" | "desert" | "forest" |
          "mountains" | "office" | "classroom" | "studio" | "rainy-street" | "snowy", options)
     builds the layers (sky, far, mid, ground, actors, front) with parallax depths and returns them:
     const set = FW.setting(stage, "night-city"); FW.character(set.actors, {...})
   Every element can be changed afterwards; sets are a starting point, not a cage. */
(function () {
  const FW = window.FW
  const NS = "http://www.w3.org/2000/svg"
  const W = () => FW.width
  const H = () => FW.height
  const host = (parent) => (typeof parent === "string" ? document.querySelector(parent) : parent)
  function svgLayer(parent, extra = "") {
    const svg = document.createElementNS(NS, "svg")
    svg.setAttribute("viewBox", "0 0 " + W() + " " + H())
    svg.setAttribute("width", "100%")
    svg.setAttribute("height", "100%")
    svg.setAttribute("preserveAspectRatio", "none")
    svg.setAttribute("style", "position:absolute;inset:0;overflow:visible;pointer-events:none;" + extra)
    host(parent).appendChild(svg)
    return svg
  }
  function node(tag, attrs, parent) {
    const el = document.createElementNS(NS, tag)
    for (const key in attrs) el.setAttribute(key, attrs[key])
    parent.appendChild(el)
    return el
  }
  let uid = 0
  function linear(svg, stops, vertical = true) {
    const defs = svg.querySelector("defs") || node("defs", {}, svg)
    const id = "fww" + ++uid
    const g = node("linearGradient", { id, x1: 0, y1: 0, x2: vertical ? 0 : 1, y2: vertical ? 1 : 0 }, defs)
    stops.forEach((color, i) => node("stop", { offset: i / Math.max(1, stops.length - 1), "stop-color": color }, g))
    return "url(#" + id + ")"
  }
  function radial(svg, color, opacity) {
    const defs = svg.querySelector("defs") || node("defs", {}, svg)
    const id = "fwr" + ++uid
    const g = node("radialGradient", { id }, defs)
    node("stop", { offset: 0, "stop-color": color, "stop-opacity": opacity }, g)
    node("stop", { offset: 1, "stop-color": color, "stop-opacity": 0 }, g)
    return "url(#" + id + ")"
  }

  FW.city = function (parent, o = {}) {
    const svg = svgLayer(parent)
    const base = o.y || H() * 0.78
    const night = (o.time || "night") === "night"
    const color = o.color || (night ? "#151a33" : "#7d8aa6")
    const density = o.density || 1
    const seed = o.seed || 11
    const windows = []
    let x = -40
    let i = 0
    while (x < W() + 40) {
      const w = (70 + FW.random(i, seed) * 120) / density
      const h = H() * (0.16 + FW.random(i + 50, seed) * 0.34) * (o.height || 1)
      node("rect", { x, y: base - h, width: w - 6, height: h + 4, fill: color }, svg)
      if (FW.random(i + 90, seed) > 0.75) node("rect", { x: x + w * 0.4, y: base - h - 26, width: 4, height: 26, fill: color }, svg)
      const cols = Math.max(2, Math.floor((w - 14) / 18))
      const rows = Math.floor((h - 20) / 26)
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          if (FW.random(i * 97 + r * 13 + c, seed) < 0.45) continue
          const win = node("rect", { x: x + 8 + c * 18, y: base - h + 14 + r * 26, width: 9, height: 13, fill: night ? "#ffd479" : "#c6d6ee", opacity: night ? 0 : 0.55 }, svg)
          windows.push({ win, on: FW.random(i * 31 + r * 7 + c, seed + 1) * 2.5 })
        }
      }
      x += w
      i++
    }
    if (night && o.lit !== false) FW.onFrame((t) => { for (const item of windows) item.win.setAttribute("opacity", t >= item.on ? 0.9 : 0.08) })
    return svg
  }

  FW.mountains = function (parent, o = {}) {
    const svg = svgLayer(parent)
    const y = o.y || H() * 0.72
    const h = o.height || H() * 0.38
    const seed = o.seed || 21
    const peaks = o.peaks || 5
    const step = (W() + 200) / peaks
    const color = o.color || "#5b6b8c"
    for (let i = 0; i < peaks; i++) {
      const cx = -100 + step * (i + 0.5) + (FW.random(i, seed) - 0.5) * step * 0.4
      const ph = h * (0.55 + FW.random(i + 7, seed) * 0.45)
      const half = step * (0.75 + FW.random(i + 3, seed) * 0.4)
      node("path", { d: "M " + (cx - half) + " " + y + " L " + cx + " " + (y - ph) + " L " + (cx + half) + " " + y + " Z", fill: color }, svg)
      node("path", { d: "M " + cx + " " + (y - ph) + " L " + (cx + half) + " " + y + " L " + (cx + half * 0.15) + " " + y + " Z", fill: "rgba(0,0,0,.12)" }, svg)
      if (o.snow !== false) node("path", { d: "M " + (cx - half * 0.22) + " " + (y - ph * 0.78) + " L " + cx + " " + (y - ph) + " L " + (cx + half * 0.22) + " " + (y - ph * 0.78) + " L " + (cx + half * 0.08) + " " + (y - ph * 0.72) + " L " + cx + " " + (y - ph * 0.8) + " L " + (cx - half * 0.1) + " " + (y - ph * 0.7) + " Z", fill: o.snowColor || "#f2f5fb" }, svg)
    }
    node("rect", { x: -200, y: y - 1, width: W() + 400, height: H() - y + 200, fill: color }, svg)
    return svg
  }

  FW.ocean = function (parent, o = {}) {
    const svg = svgLayer(parent)
    const y = o.y || H() * 0.66
    const fill = linear(svg, o.colors || ["#1e6fa8", "#0b3a63"])
    node("rect", { x: -200, y, width: W() + 400, height: H() - y + 200, fill }, svg)
    const lines = []
    for (let i = 0; i < (o.waves || 7); i++) {
      lines.push(node("path", { fill: "none", stroke: "rgba(255,255,255," + (0.35 - i * 0.03).toFixed(2) + ")", "stroke-width": 3, "stroke-linecap": "round" }, svg))
    }
    const glint = node("ellipse", { cx: o.glintX || W() * 0.72, cy: y + 30, rx: W() * 0.12, ry: 10, fill: "rgba(255,240,200,.35)" }, svg)
    FW.onFrame((t) => {
      lines.forEach((line, i) => {
        const yy = y + 24 + i * ((H() - y) / (lines.length + 1))
        let d = ""
        for (let x = -40; x <= W() + 40; x += 40) {
          const wave = Math.sin(x * 0.012 + t * (1.4 - i * 0.08) + i) * (6 + i * 2)
          d += (x === -40 ? "M" : "L") + x + " " + (yy + wave).toFixed(1) + " "
        }
        line.setAttribute("d", d)
      })
      glint.setAttribute("rx", (W() * (0.1 + Math.sin(t * 1.3) * 0.015)).toFixed(1))
    })
    return svg
  }

  FW.desert = function (parent, o = {}) {
    const svg = svgLayer(parent)
    const y = o.y || H() * 0.7
    const seed = o.seed || 31
    const colors = o.colors || ["#e9b872", "#d99a52", "#c47f3a"]
    colors.forEach((color, layer) => {
      const yy = y + layer * H() * 0.07
      let d = "M -50 " + H() + " L -50 " + yy
      for (let x = -50; x <= W() + 50; x += 160) d += " Q " + (x + 80) + " " + (yy - 40 - FW.random(x + layer, seed) * 60) + " " + (x + 160) + " " + yy
      node("path", { d: d + " L " + (W() + 50) + " " + H() + " Z", fill: color }, svg)
    })
    return svg
  }

  FW.space = function (parent, o = {}) {
    const svg = svgLayer(parent)
    node("rect", { x: -200, y: -200, width: W() + 400, height: H() + 400, fill: linear(svg, ["#05040f", "#120a2e", "#05040f"]) }, svg)
    if (o.nebula !== false) {
      node("ellipse", { cx: W() * 0.3, cy: H() * 0.4, rx: W() * 0.45, ry: H() * 0.35, fill: radial(svg, o.nebula || "#7b2ff7", 0.35) }, svg)
      node("ellipse", { cx: W() * 0.75, cy: H() * 0.65, rx: W() * 0.35, ry: H() * 0.3, fill: radial(svg, "#00b4d8", 0.22) }, svg)
    }
    const stars = []
    for (let i = 0; i < (o.stars || 220); i++) {
      stars.push({ el: node("circle", { cx: FW.random(i, 41) * W(), cy: FW.random(i + 500, 41) * H(), r: 0.6 + FW.random(i + 900, 41) * 1.8, fill: "#fff" }, svg), k: i })
    }
    FW.onFrame((t) => { for (const s of stars) s.el.setAttribute("opacity", (0.45 + 0.55 * Math.abs(Math.sin(t * 0.8 + s.k))).toFixed(2)) })
    for (const planet of o.planets || [{ x: W() * 0.84, y: H() * 0.2, r: H() * 0.1, color: "#f4a261", ring: true }]) {
      const fill = linear(svg, [planet.color || "#f4a261", "#3a1f4d"], false)
      node("circle", { cx: planet.x, cy: planet.y, r: planet.r, fill }, svg)
      if (planet.ring) node("ellipse", { cx: planet.x, cy: planet.y, rx: planet.r * 1.7, ry: planet.r * 0.38, fill: "none", stroke: "rgba(255,230,190,.6)", "stroke-width": planet.r * 0.08, transform: "rotate(-18 " + planet.x + " " + planet.y + ")" }, svg)
    }
    return svg
  }

  FW.road = function (parent, o = {}) {
    const svg = svgLayer(parent)
    const y = o.y || H() * 0.8
    node("rect", { x: -200, y, width: W() + 400, height: H() - y + 200, fill: o.color || "#3a3d46" }, svg)
    node("rect", { x: -200, y, width: W() + 400, height: 10, fill: "#8d8f99" }, svg)
    const dashes = []
    for (let i = 0; i < 14; i++) dashes.push(node("rect", { y: y + (H() - y) * 0.45, width: 110, height: 12, rx: 4, fill: o.dashes || "#f1f1f1" }, svg))
    FW.onFrame((t) => dashes.forEach((dash, i) => dash.setAttribute("x", ((((i * 200 - t * (o.speed === undefined ? 260 : o.speed)) % (W() + 400)) + W() + 400) % (W() + 400) - 200).toFixed(1))))
    return svg
  }

  FW.office = function (parent, o = {}) {
    const svg = svgLayer(parent)
    node("rect", { x: -200, y: -200, width: W() + 400, height: H() + 400, fill: o.wall || "#e9e4dc" }, svg)
    node("rect", { x: W() * 0.58, y: H() * 0.12, width: W() * 0.3, height: H() * 0.38, rx: 8, fill: linear(svg, o.sky || ["#7fc4ff", "#d6efff"]), stroke: "#cfc6b9", "stroke-width": 14 }, svg)
    node("rect", { x: -200, y: H() * 0.78, width: W() + 400, height: H(), fill: o.floor || "#b89b7a" }, svg)
    const deskY = H() * 0.66
    node("rect", { x: W() * 0.12, y: deskY, width: W() * 0.42, height: 22, rx: 6, fill: o.desk || "#6b4f3a" }, svg)
    node("rect", { x: W() * 0.14, y: deskY + 22, width: 18, height: H() * 0.13, fill: o.desk || "#6b4f3a" }, svg)
    node("rect", { x: W() * 0.5, y: deskY + 22, width: 18, height: H() * 0.13, fill: o.desk || "#6b4f3a" }, svg)
    node("rect", { x: W() * 0.24, y: deskY - H() * 0.2, width: W() * 0.16, height: H() * 0.17, rx: 8, fill: "#1d1f27" }, svg)
    const screen = node("rect", { x: W() * 0.245, y: deskY - H() * 0.192, width: W() * 0.15, height: H() * 0.154, rx: 5, fill: o.screen || "#3a86ff" }, svg)
    node("rect", { x: W() * 0.31, y: deskY - H() * 0.03, width: W() * 0.02, height: H() * 0.03, fill: "#1d1f27" }, svg)
    FW.onFrame((t) => screen.setAttribute("opacity", (0.85 + Math.sin(t * 3) * 0.08).toFixed(2)))
    return svg
  }

  function weather(parent, o, kind) {
    const canvas = document.createElement("canvas")
    canvas.width = W()
    canvas.height = H()
    canvas.style.cssText = "position:absolute;inset:0;width:100%;height:100%;pointer-events:none"
    host(parent).appendChild(canvas)
    const ctx = canvas.getContext("2d")
    const count = Math.round((o.amount || 1) * (kind === "rain" ? 420 : 260))
    const angle = o.angle === undefined ? (kind === "rain" ? 0.18 : 0) : o.angle
    FW.onFrame((t) => {
      ctx.clearRect(0, 0, W(), H())
      ctx.strokeStyle = o.color || (kind === "rain" ? "rgba(200,220,255,.55)" : "rgba(255,255,255,.9)")
      ctx.fillStyle = o.color || "rgba(255,255,255,.9)"
      ctx.lineWidth = 2
      for (let i = 0; i < count; i++) {
        const speed = kind === "rain" ? 1400 + FW.random(i, 3) * 700 : 60 + FW.random(i, 3) * 80
        const y = ((FW.random(i + 7, 3) * (H() + 100) + t * speed) % (H() + 100)) - 50
        let x = FW.random(i + 13, 3) * (W() + 300) - 150 + y * angle
        if (kind === "snow") x += Math.sin(t * 1.2 + i) * 18
        if (kind === "rain") { ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + 22 * angle, y + 22); ctx.stroke() }
        else { ctx.beginPath(); ctx.arc(x, y, 1.5 + FW.random(i + 3, 9) * 3, 0, Math.PI * 2); ctx.fill() }
      }
    })
    return canvas
  }
  FW.rain = (parent, o = {}) => weather(parent, o, "rain")
  FW.snow = (parent, o = {}) => weather(parent, o, "snow")

  FW.spotlight = function (parent, o = {}) {
    const svg = svgLayer(parent, "mix-blend-mode:screen")
    const x = o.x || W() / 2
    const cone = node("path", { d: "M " + (x - 40) + " -20 L " + (x + 40) + " -20 L " + (x + W() * 0.16) + " " + H() * 0.92 + " L " + (x - W() * 0.16) + " " + H() * 0.92 + " Z", fill: linear(svg, [o.color || "rgba(255,240,200,.55)", "rgba(255,240,200,.05)"]) }, svg)
    node("ellipse", { cx: x, cy: H() * 0.92, rx: W() * 0.17, ry: H() * 0.04, fill: radial(svg, "#fff4d0", 0.5) }, svg)
    FW.onFrame((t) => cone.setAttribute("opacity", (0.85 + Math.sin(t * 2.2) * 0.1).toFixed(2)))
    return svg
  }

  // ------------------------------------------------------------ whole sets
  const DEPTHS = { sky: 0.15, far: 0.35, mid: 0.65, ground: 1, actors: 1, front: 1.25 }
  function layers(stage) {
    const root = host(stage)
    const made = {}
    for (const name of Object.keys(DEPTHS)) {
      const div = document.createElement("div")
      div.className = "layer fw-set-" + name
      div.setAttribute("data-depth", DEPTHS[name])
      div.style.cssText = "position:absolute;inset:-160px"
      const inner = document.createElement("div")
      inner.style.cssText = "position:absolute;left:160px;top:160px;width:" + W() + "px;height:" + H() + "px"
      div.appendChild(inner)
      root.appendChild(div)
      made[name] = inner
    }
    return made
  }
  const SETS = {
    "day-meadow": (L, o) => { FW.sky(L.sky, { time: "day" }); FW.sun(L.sky, {}); FW.clouds(L.far, { count: 6 }); FW.hills(L.far, { color: "#8fd18f", y: H() * 0.66, seed: 4 }); FW.hills(L.mid, { color: "#5fb35f", y: H() * 0.74, seed: 8 }); FW.ground(L.ground, { color: "#4f9e4f" }); FW.grass(L.front, { y: H() * 0.98, count: 90, color: "#3f8f45" }); if (o.trees !== false) { FW.tree(L.mid, { x: W() * 0.12, y: H() * 0.76, size: 1.1 }); FW.tree(L.mid, { x: W() * 0.88, y: H() * 0.75, size: 0.9, kind: "pine" }) } },
    "sunset-hills": (L) => { FW.sky(L.sky, { time: "sunset" }); FW.sun(L.sky, { y: H() * 0.48, color: "#ffb347" }); FW.clouds(L.far, { count: 4, color: "#ffd1dc", opacity: 0.6 }); FW.hills(L.far, { color: "#6b3e75", y: H() * 0.68, seed: 3 }); FW.hills(L.mid, { color: "#4a2a5c", y: H() * 0.76, seed: 9 }); FW.ground(L.ground, { color: "#2f1d3f" }); FW.grass(L.front, { y: H() * 0.98, count: 80, color: "#24142f" }) },
    "night-city": (L) => { FW.sky(L.sky, { time: "night" }); FW.stars(L.sky, { count: 140 }); FW.moon(L.sky, {}); FW.city(L.far, { color: "#1b2147", height: 1.2, seed: 5 }); FW.city(L.mid, { color: "#10142e", seed: 9 }); FW.road(L.ground, { y: H() * 0.82, speed: 0 }) },
    "city-day": (L) => { FW.sky(L.sky, { time: "day" }); FW.clouds(L.far, { count: 5 }); FW.city(L.far, { time: "day", color: "#9fb0cc", height: 1.2, seed: 5 }); FW.city(L.mid, { time: "day", color: "#71809c", seed: 9 }); FW.road(L.ground, { y: H() * 0.82, speed: 0 }) },
    "rainy-street": (L) => { FW.sky(L.sky, { time: "storm" }); FW.city(L.far, { color: "#2a3142", seed: 6 }); FW.road(L.ground, { y: H() * 0.82, speed: 0, color: "#2b2e36" }); FW.rain(L.front, { amount: 1.2 }) },
    "ocean": (L) => { FW.sky(L.sky, { time: "day", colors: ["#57a9ff", "#cdeeff"] }); FW.sun(L.sky, { y: H() * 0.25 }); FW.clouds(L.far, { count: 4 }); FW.ocean(L.mid, { y: H() * 0.6 }); FW.desert(L.ground, { y: H() * 0.86, colors: ["#f1d39a"] }) },
    "space": (L, o) => { FW.space(L.sky, o) },
    "desert": (L) => { FW.sky(L.sky, { colors: ["#f8b26a", "#fde2b0"] }); FW.sun(L.sky, { y: H() * 0.3, color: "#fff2c4" }); FW.desert(L.mid, { y: H() * 0.68 }) },
    "forest": (L) => { FW.sky(L.sky, { colors: ["#9ad0c2", "#e8f6ef"] }); FW.hills(L.far, { color: "#4b8b6b", y: H() * 0.66 }); for (let i = 0; i < 9; i++) FW.tree(L.mid, { x: (i + 0.5) * W() / 9, y: H() * (0.76 + FW.random(i, 7) * 0.05), size: 0.8 + FW.random(i + 3, 7) * 0.6, kind: i % 3 ? "pine" : "round" }); FW.ground(L.ground, { color: "#2f6b4f" }); FW.grass(L.front, { y: H() * 0.98, count: 90, color: "#24563e" }) },
    "mountains": (L) => { FW.sky(L.sky, { time: "dawn" }); FW.mountains(L.far, { color: "#7b86b5", y: H() * 0.7, seed: 3 }); FW.mountains(L.mid, { color: "#4d5687", y: H() * 0.8, seed: 8, height: H() * 0.3, snow: false }); FW.ground(L.ground, { color: "#3c446c", y: H() * 0.86 }) },
    "office": (L, o) => { FW.office(L.sky, o) },
    "classroom": (L) => { FW.room(L.sky, { wall: "#f3e9d2", floor: "#c8a97e" }) },
    "studio": (L, o) => { FW.sky(L.sky, { colors: o.colors || ["#0b0d17", "#1a1d33"] }); FW.spotlight(L.far, { x: W() * 0.5 }); FW.ground(L.ground, { color: "#14162a", y: H() * 0.86 }) },
    "snowy": (L) => { FW.sky(L.sky, { colors: ["#b9c9e6", "#eef3fb"] }); FW.mountains(L.far, { color: "#c4d0e6", y: H() * 0.7 }); FW.ground(L.ground, { color: "#f4f7fc", y: H() * 0.8 }); FW.snow(L.front, { amount: 1 }) },
  }
  FW.sets = Object.keys(SETS)
  FW.setting = function (stage, name, o = {}) {
    const L = layers(stage)
    const build = SETS[name] || SETS["day-meadow"]
    build(L, o)
    return L
  }
})()
