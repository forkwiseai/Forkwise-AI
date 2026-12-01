/* Forkwise Motion effects: After Effects style building blocks, all pure functions of time.

   Shape layers   FW.shape(parent, { type: "rect|ellipse|star|polygon|line|path", x, y, w, h, r, points, inner, d, radius,
                                      fill, stroke, strokeWidth, cap, join, gradient: [from, to, angle],
                                      repeater: { count, x, y, rotate, scale, opacity }, trim: { start, end, offset } })
                  FW.trim(shape, { start: [0, 0], end: [0, 1], offset: [0, 0.25] }, at, dur, ease)   // trim paths
   Effects        const fx = FW.fx(target, "glow|chromatic|grain|ripple", { ...params });  fx.to({ radius: 30 }, at, dur, ease)
   Adjustment     FW.adjust(parent, { blur, brightness, contrast, saturate, hue, grayscale, sepia })  // filters everything below
                  animate with FW.tween(layer, { "--adj-blur": 12 }, at, dur)
   Masks          FW.mask(target, { x, y, radius, feather })  // soft circle reveal, animate "--mask-r"
   Vignette       FW.vignette(parent, { strength, softness, color })
   Blend modes    any CSS: FW.set(el, { mixBlendMode: "screen" }) or "multiply", "overlay", "soft-light", "lighten"...
   Motion blur    project.json "motion_blur": true (renders several moments per frame, like the AE shutter) */
(function () {
  const FW = window.FW
  if (!FW) return
  const SVG = "http://www.w3.org/2000/svg"
  const clamp = FW.clamp
  let counter = 0
  const uid = (prefix) => prefix + "-" + FW.scene.index + "-" + ++counter

  function host(parent) {
    if (typeof parent === "string") return document.querySelector(parent)
    return parent && parent.length !== undefined && !(parent instanceof Element) ? parent[0] : parent
  }
  function node(tag, attrs, parent) {
    const el = document.createElementNS(SVG, tag)
    for (const key in attrs) if (attrs[key] !== undefined && attrs[key] !== null) el.setAttribute(key, attrs[key])
    if (parent) parent.appendChild(el)
    return el
  }
  function num(value, fallback) {
    const n = parseFloat(value)
    return Number.isFinite(n) ? n : fallback
  }

  // ------------------------------------------------------------ shape layers
  function shapePath(o) {
    const type = o.type || "rect"
    if (type === "path") return o.d || ""
    if (type === "rect") {
      const w = o.w || 200, h = o.h || 200, x = -w / 2, y = -h / 2, r = Math.min(o.radius || 0, w / 2, h / 2)
      if (!r) return "M" + x + " " + y + "H" + (x + w) + "V" + (y + h) + "H" + x + "Z"
      return "M" + (x + r) + " " + y + "H" + (x + w - r) + "A" + r + " " + r + " 0 0 1 " + (x + w) + " " + (y + r) + "V" + (y + h - r) + "A" + r + " " + r + " 0 0 1 " + (x + w - r) + " " + (y + h) +
        "H" + (x + r) + "A" + r + " " + r + " 0 0 1 " + x + " " + (y + h - r) + "V" + (y + r) + "A" + r + " " + r + " 0 0 1 " + (x + r) + " " + y + "Z"
    }
    if (type === "ellipse") {
      const rx = (o.w || (o.r || 100) * 2) / 2, ry = (o.h || (o.r || 100) * 2) / 2
      return "M" + -rx + " 0A" + rx + " " + ry + " 0 1 1 " + rx + " 0A" + rx + " " + ry + " 0 1 1 " + -rx + " 0Z"
    }
    if (type === "line") {
      const w = o.w || 300
      return "M" + -w / 2 + " 0H" + w / 2
    }
    if (type === "star" || type === "polygon") {
      const count = Math.max(3, o.points || (type === "star" ? 5 : 6))
      const outer = o.r || 100
      const inner = type === "star" ? outer * (o.inner === undefined ? 0.45 : o.inner) : outer
      const steps = type === "star" ? count * 2 : count
      let d = ""
      for (let i = 0; i < steps; i++) {
        const radius = type === "star" && i % 2 ? inner : outer
        const angle = (i / steps) * Math.PI * 2 - Math.PI / 2
        d += (i ? "L" : "M") + (Math.cos(angle) * radius).toFixed(2) + " " + (Math.sin(angle) * radius).toFixed(2)
      }
      return d + "Z"
    }
    return ""
  }

  function paint(svg, o, id) {
    if (o.gradient && o.fill !== "none") {
      const [from, to, angle = 90] = o.gradient
      const a = (angle * Math.PI) / 180
      const gradient = node("linearGradient", { id, x1: 0.5 - Math.cos(a) / 2, y1: 0.5 - Math.sin(a) / 2, x2: 0.5 + Math.cos(a) / 2, y2: 0.5 + Math.sin(a) / 2 }, svg.querySelector("defs"))
      node("stop", { offset: 0, "stop-color": from }, gradient)
      node("stop", { offset: 1, "stop-color": to }, gradient)
      return "url(#" + id + ")"
    }
    return o.fill === undefined ? (o.stroke ? "none" : "#ffffff") : o.fill
  }

  /** One SVG covering the parent, created once per parent, so shapes can be placed in scene pixels. */
  function canvasFor(parent) {
    const el = host(parent)
    if (!el) throw new Error("FW.shape: parent not found")
    if (!el.__fwShapes) {
      const svg = node("svg", { viewBox: "0 0 " + FW.width + " " + FW.height, width: FW.width, height: FW.height })
      svg.style.cssText = "position:absolute;left:0;top:0;width:100%;height:100%;overflow:visible;pointer-events:none"
      node("defs", {}, svg)
      el.appendChild(svg)
      el.__fwShapes = svg
    }
    return el.__fwShapes
  }

  FW.shape = function (parent, o = {}) {
    const svg = canvasFor(parent)
    const group = node("g", {}, svg)
    const x = o.x === undefined ? FW.width / 2 : o.x
    const y = o.y === undefined ? FW.height / 2 : o.y
    // the group sits at the shape's centre, so scale/rotate tweens pivot like an AE anchor point
    group.style.transformOrigin = x + "px " + y + "px"
    group.style.transformBox = "view-box"
    const d = shapePath(o)
    const count = Math.max(1, Math.round((o.repeater && o.repeater.count) || 1))
    const copies = []
    const fill = paint(svg, o, uid("grad"))
    for (let i = 0; i < count; i++) {
      const rep = o.repeater || {}
      const wrap = node("g", {}, group)
      const t = count > 1 ? i / (count - 1) : 0
      const scale = rep.scale === undefined ? 1 : Math.pow(rep.scale, i)
      wrap.setAttribute("transform", "translate(" + (x + (rep.x || 0) * i) + " " + (y + (rep.y || 0) * i) + ") rotate(" + (rep.rotate || 0) * i + ") scale(" + scale + ")")
      if (rep.opacity !== undefined) wrap.setAttribute("opacity", 1 + (rep.opacity - 1) * t)
      const path = node("path", {
        d, pathLength: 1, fill, stroke: o.stroke || "none", "stroke-width": o.strokeWidth === undefined ? (o.stroke ? 6 : 0) : o.strokeWidth,
        "stroke-linecap": o.cap || "round", "stroke-linejoin": o.join || "round", "vector-effect": o.scaleStroke === false ? "non-scaling-stroke" : undefined,
      }, wrap)
      copies.push(path)
    }
    group.__fwPaths = copies
    group.style.setProperty("--trim-start", String((o.trim && o.trim.start) || 0))
    group.style.setProperty("--trim-end", String(o.trim && o.trim.end !== undefined ? o.trim.end : 1))
    group.style.setProperty("--trim-offset", String((o.trim && o.trim.offset) || 0))
    group.__fwTrim = Boolean(o.trim) || null
    shapes.push(group)
    return group
  }

  const shapes = []
  /** FW.trim(shape, { start: [from, to], end: [from, to], offset: [from, to] }, at, dur, ease)  trim paths: 0 to 1 along the outline. */
  FW.trim = function (target, props, at = 0, dur = 1, ease = "inOut") {
    const from = {}, to = {}
    for (const key of ["start", "end", "offset"]) {
      if (!props[key]) continue
      const [a, b] = Array.isArray(props[key]) ? props[key] : [props[key], props[key]]
      from["--trim-" + key] = a
      to["--trim-" + key] = b
    }
    const els = typeof target === "string" ? Array.from(document.querySelectorAll(target)) : [target]
    els.forEach((el) => { el.__fwTrim = true })
    return FW.fromTo(els, from, to, at, dur, ease)
  }

  function applyTrim(group) {
    const read = (name, fallback) => num(group.style.getPropertyValue("--trim-" + name), fallback)
    const start = read("start", 0), end = read("end", 1), offset = read("offset", 0)
    const lo = clamp(Math.min(start, end), 0, 1), hi = clamp(Math.max(start, end), 0, 1)
    const length = hi - lo
    for (const path of group.__fwPaths) {
      if (length >= 0.9999) {
        path.style.strokeDasharray = ""
        path.style.strokeDashoffset = ""
        path.style.strokeOpacity = ""
      } else if (length <= 0.0001) {
        path.style.strokeOpacity = 0
      } else {
        path.style.strokeOpacity = ""
        path.style.strokeDasharray = length + " " + (1 - length + 0.0001)
        path.style.strokeDashoffset = -(lo + offset)
      }
    }
  }

  // ------------------------------------------------------------ effects (SVG filters with animatable parameters)
  const EFFECTS = {
    glow: {
      defaults: { radius: 18, intensity: 1.2, threshold: 0 },
      build(f) {
        const src = node("feComponentTransfer", { in: "SourceGraphic", result: "cut" }, f)
        node("feFuncR", { type: "linear" }, src); node("feFuncG", { type: "linear" }, src); node("feFuncB", { type: "linear" }, src)
        const blur = node("feGaussianBlur", { in: "cut", stdDeviation: 0, result: "blur" }, f)
        const boost = node("feComponentTransfer", { in: "blur", result: "boost" }, f)
        node("feFuncR", { type: "linear" }, boost); node("feFuncG", { type: "linear" }, boost); node("feFuncB", { type: "linear" }, boost); node("feFuncA", { type: "linear" }, boost)
        const merge = node("feMerge", {}, f)
        node("feMergeNode", { in: "boost" }, merge)
        node("feMergeNode", { in: "SourceGraphic" }, merge)
        return { cut: src, blur, boost }
      },
      update(parts, p) {
        const slope = 1 / Math.max(0.001, 1 - p.threshold), intercept = -p.threshold / Math.max(0.001, 1 - p.threshold)
        for (const fn of parts.cut.children) { fn.setAttribute("slope", slope); fn.setAttribute("intercept", intercept) }
        parts.blur.setAttribute("stdDeviation", Math.max(0, p.radius))
        for (const fn of parts.boost.children) fn.setAttribute("slope", p.intensity)
      },
    },
    chromatic: {
      defaults: { amount: 6, angle: 0 },
      build(f) {
        const channel = (name, matrix) => {
          node("feColorMatrix", { in: "SourceGraphic", type: "matrix", values: matrix, result: name + "c" }, f)
          return node("feOffset", { in: name + "c", dx: 0, dy: 0, result: name }, f)
        }
        const r = channel("r", "1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0")
        const g = channel("g", "0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0")
        const b = channel("b", "0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0")
        node("feBlend", { in: "r", in2: "g", mode: "screen", result: "rg" }, f)
        node("feBlend", { in: "rg", in2: "b", mode: "screen" }, f)
        return { r, b }
      },
      update(parts, p) {
        const a = (p.angle * Math.PI) / 180
        parts.r.setAttribute("dx", Math.cos(a) * p.amount); parts.r.setAttribute("dy", Math.sin(a) * p.amount)
        parts.b.setAttribute("dx", -Math.cos(a) * p.amount); parts.b.setAttribute("dy", -Math.sin(a) * p.amount)
      },
    },
    grain: {
      defaults: { amount: 0.18, size: 1.6, speed: 24 },
      build(f) {
        const noise = node("feTurbulence", { type: "fractalNoise", baseFrequency: 0.8, numOctaves: 1, seed: 1, result: "n" }, f)
        const gray = node("feColorMatrix", { in: "n", type: "matrix", values: "0.33 0.33 0.33 0 0  0.33 0.33 0.33 0 0  0.33 0.33 0.33 0 0  0 0 0 0 1", result: "g" }, f)
        const faded = node("feComponentTransfer", { in: "g", result: "gf" }, f)
        node("feFuncA", { type: "linear", slope: 0, intercept: 0.2 }, faded)
        node("feBlend", { in: "gf", in2: "SourceGraphic", mode: "overlay", result: "mixed" }, f)
        node("feComposite", { in: "mixed", in2: "SourceGraphic", operator: "in" }, f)
        return { noise, faded }
      },
      update(parts, p, t) {
        parts.noise.setAttribute("baseFrequency", 0.9 / Math.max(0.5, p.size))
        parts.noise.setAttribute("seed", 1 + Math.floor(t * p.speed) % 97)
        parts.faded.firstChild.setAttribute("intercept", clamp(p.amount, 0, 1))
      },
    },
    ripple: {
      defaults: { scale: 24, frequency: 0.012, speed: 1.2 },
      build(f) {
        const noise = node("feTurbulence", { type: "turbulence", baseFrequency: 0.012, numOctaves: 2, seed: 4, result: "n" }, f)
        const map = node("feDisplacementMap", { in: "SourceGraphic", in2: "n", scale: 0, xChannelSelector: "R", yChannelSelector: "G" }, f)
        return { noise, map }
      },
      update(parts, p, t) {
        const wobble = 1 + 0.12 * Math.sin(t * p.speed * 2.4)
        parts.noise.setAttribute("baseFrequency", p.frequency * wobble + " " + p.frequency * (2 - wobble))
        parts.map.setAttribute("scale", p.scale)
      },
    },
  }

  /** FW.fx(target, "glow", { radius: 20 }) returns { to(params, at, dur, ease), set(params) }.
      Effects work on one element; put it on a wrapper if that element also tweens blur, brightness or other CSS filters. */
  FW.fx = function (target, name, params = {}) {
    const def = EFFECTS[name]
    if (!def) throw new Error("FW.fx: unknown effect " + name + ". Use " + Object.keys(EFFECTS).join(", ") + ".")
    const el = host(target)
    if (!el) throw new Error("FW.fx: target not found")
    const svg = node("svg", { width: 0, height: 0 })
    svg.style.cssText = "position:absolute;width:0;height:0;pointer-events:none"
    const id = uid("fx-" + name)
    const filter = node("filter", { id, x: "-30%", y: "-30%", width: "160%", height: "160%", "color-interpolation-filters": "sRGB" }, node("defs", {}, svg))
    const parts = def.build(filter)
    document.body.appendChild(svg)
    const previous = el.style.filter
    el.style.filter = (previous && previous !== "none" ? previous + " " : "") + "url(#" + id + ")"
    // the numbers live as CSS variables on a hidden element, so the normal tweens can animate them
    const store = document.createElement("div")
    store.style.display = "none"
    document.body.appendChild(store)
    const all = Object.assign({}, def.defaults, params)
    for (const key in all) store.style.setProperty("--p-" + key, String(all[key]))
    const read = () => {
      const p = {}
      for (const key in def.defaults) p[key] = num(store.style.getPropertyValue("--p-" + key), def.defaults[key])
      return p
    }
    FW.onFrame((t) => def.update(parts, read(), t))
    def.update(parts, read(), 0)
    const prefixed = (props) => {
      const out = {}
      for (const key in props) out["--p-" + key] = props[key]
      return out
    }
    return {
      el, store,
      to(next, at = 0, dur = 1, ease = "smooth") { FW.tween(store, prefixed(next), at, dur, ease); return this },
      fromTo(from, next, at = 0, dur = 1, ease = "smooth") { FW.fromTo(store, prefixed(from), prefixed(next), at, dur, ease); return this },
      set(next, at = 0) { FW.set(store, prefixed(next), at); return this },
    }
  }

  // ------------------------------------------------------------ adjustment layer: filters everything below it
  const ADJ = { blur: [0, "px"], brightness: [1, ""], contrast: [1, ""], saturate: [1, ""], hue: [0, "deg"], grayscale: [0, ""], sepia: [0, ""] }
  FW.adjust = function (parent, o = {}) {
    const layer = document.createElement("div")
    layer.style.cssText = "position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none"
    host(parent).appendChild(layer)
    for (const key in ADJ) layer.style.setProperty("--adj-" + key, String(o[key] === undefined ? ADJ[key][0] : o[key]))
    const apply = () => {
      const parts = []
      for (const key in ADJ) {
        const v = num(layer.style.getPropertyValue("--adj-" + key), ADJ[key][0])
        const css = key === "hue" ? "hue-rotate" : key
        parts.push(css + "(" + v + ADJ[key][1] + ")")
      }
      layer.style.backdropFilter = layer.style.webkitBackdropFilter = parts.join(" ")
    }
    FW.onFrame(apply)
    apply()
    return layer
  }

  // ------------------------------------------------------------ soft circular mask (reveal / spotlight)
  FW.mask = function (target, o = {}) {
    const els = typeof target === "string" ? Array.from(document.querySelectorAll(target)) : [host(target)]
    els.forEach((el) => {
      el.style.setProperty("--mask-x", String(o.x === undefined ? 50 : o.x) + "%")
      el.style.setProperty("--mask-y", String(o.y === undefined ? 50 : o.y) + "%")
      el.style.setProperty("--mask-r", String(o.radius === undefined ? 40 : o.radius) + "%")
      el.style.setProperty("--mask-f", String(o.feather === undefined ? 8 : o.feather) + "%")
      const image = "radial-gradient(circle at var(--mask-x) var(--mask-y), #000 calc(var(--mask-r) - var(--mask-f)), transparent var(--mask-r))"
      el.style.maskImage = el.style.webkitMaskImage = image
    })
    return els.length === 1 ? els[0] : els
  }

  // ------------------------------------------------------------ vignette
  FW.vignette = function (parent, o = {}) {
    const el = document.createElement("div")
    const strength = o.strength === undefined ? 0.55 : o.strength
    const soft = o.softness === undefined ? 55 : o.softness
    el.style.cssText = "position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;background:radial-gradient(ellipse at center, transparent " + soft + "%, " + (o.color || "#000") + " 150%);opacity:" + strength
    host(parent).appendChild(el)
    return el
  }

  FW.onFrame(() => {
    for (const group of shapes) if (group.__fwTrim) applyTrim(group)
  })
})()
