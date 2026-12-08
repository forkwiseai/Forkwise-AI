/* Forkwise Motion helpers (global FW). Everything here is a pure function of time,
   so any frame can be rendered on its own and the result is the same every run.

   Core:      FW.tween, FW.set, FW.keys, FW.stagger, FW.onFrame, FW.ease, FW.camera
   Text:      FW.split, FW.typewriter, FW.count
   Drawing:   FW.draw (path draw-on), FW.particles, FW.wiggle, FW.noise
   Story:     FW.character (rigged vector characters), FW.scenery (sky, sun, clouds, hills, trees, house, stars)
   Sound:     FW.lines / FW.words (voice timings of this scene), FW.duration */
(function () {
  const FW = {}
  window.FW = FW
  const scene = window.FW_SCENE || { index: 0, duration: 5, lines: [], fps: 30, width: 1920, height: 1080, language: "en" }
  FW.scene = scene
  FW.width = scene.width
  FW.height = scene.height
  FW.lines = scene.lines || []
  FW.words = (who) => {
    const list = []
    for (const line of FW.lines) if (!who || line.who === who) for (const word of line.words || []) list.push(word)
    return list
  }
  Object.defineProperty(FW, "duration", {
    get: () => scene.duration,
    set: (value) => { scene.duration = Number(value) || scene.duration; scene.durationSet = true },
  })
  FW.t = 0

  // ------------------------------------------------------------ word cues (sync anything to the voice)
  const normWord = (s) => String(s == null ? "" : s).toLowerCase().normalize("NFKC")
    .replace(/ي/g, "ی").replace(/ى/g, "ی").replace(/ك/g, "ک").replace(/[أإآ]/g, "ا")
    .replace(/[‌‍ً-ٰٟـ]/g, "")
    .replace(/[^\p{L}\p{N}]+/gu, " ").trim()
  function spokenTokens(who) {
    const out = []
    ;(FW.lines || []).forEach((line, li) => {
      if (who && line.who !== who) return
      ;(line.words || []).forEach((w, wi) => {
        for (const part of normWord(w.text).split(" ")) if (part) out.push({ token: part, word: w, line: li, index: wi })
      })
    })
    return out
  }
  function editDistance(a, b) {
    const row = Array.from({ length: b.length + 1 }, (_, i) => i)
    for (let i = 1; i <= a.length; i++) {
      let prev = row[0]
      row[0] = i
      for (let j = 1; j <= b.length; j++) {
        const keep = row[j]
        row[j] = Math.min(row[j] + 1, row[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1))
        prev = keep
      }
    }
    return row[b.length]
  }
  /** The spoken word closest to a phrase that is not said exactly (a typo, another form of the word, a synonym's
      first word), or null when nothing is close. Tries every word of the phrase. */
  function nearestWord(phrase, o = {}) {
    const list = spokenTokens(o.who)
    let best = null, score = 0.67
    for (const want of normWord(phrase).split(" ").filter((w) => w.length > 2)) {
      for (const item of list) {
        const ratio = editDistance(want, item.token) / Math.max(want.length, item.token.length)
        if (ratio < score) { score = ratio; best = { start: item.word.start, end: item.word.end, text: item.word.text, line: item.line } }
      }
    }
    return best
  }
  /** FW.find("two people", { who }) -> every place those words are spoken: [{ start, end, text, line }] */
  FW.find = function (phrase, o = {}) {
    const want = normWord(phrase).split(" ").filter(Boolean)
    if (!want.length) return []
    const list = spokenTokens(o.who)
    const found = []
    for (const exact of [true, false]) {
      for (let i = 0; i + want.length <= list.length; i++) {
        let ok = true
        for (let j = 0; j < want.length && ok; j++) {
          const got = list[i + j].token
          ok = exact ? got === want[j] : got.startsWith(want[j]) || want[j].startsWith(got) && got.length > 2
        }
        if (ok) {
          const first = list[i].word, last = list[i + want.length - 1].word
          found.push({ start: first.start, end: last.end, text: list.slice(i, i + want.length).map((x) => x.word.text).join(" "), line: list[i].line, key: !!first.key })
        }
      }
      if (found.length) break
    }
    return found
  }
  /** FW.at("survived") -> the second that word starts in this scene's voice.
      "survived:end" = when it ends, "survived@2" = its 2nd time, "survived+0.3" / "survived-0.2" = offset.
      Every FW time ("at", keys "t", camera "t", character actions) accepts these strings directly. */
  FW.at = function (query, o = {}) {
    if (typeof query === "number") return query
    if (query == null) return 0
    const m = /^\s*(.*?)\s*(?::(start|end))?\s*(?:@(\d+))?\s*(?:([+-])\s*(\d*\.?\d+))?\s*$/.exec(String(query))
    const phrase = m ? m[1] : String(query)
    if (/^-?\d*\.?\d+$/.test(phrase.trim()) && !m[2] && !m[3]) return Number(phrase) + (m && m[4] ? (m[4] === "-" ? -1 : 1) * Number(m[5]) : 0)
    const nth = Number((m && m[3]) || o.nth || 1)
    const hits = FW.find(phrase, o)
    let hit = hits[nth - 1] || hits[hits.length - 1] || nearestWord(phrase, o)
    if (!hit) {
      // A cue that matches nothing must not kill the scene (everything after it would never animate).
      // Warn, and put the moment where the scene's words are, so the beat still lands in the voice.
      const spoken = spokenTokens(o.who).map((x) => x.word.text).filter((w, i, a) => a.indexOf(w) === i).join(" ")
      console.warn('FW.at("' + query + '"): "' + phrase + '" is not spoken in this scene, so it was placed by guess. Words in its lines: ' + spoken.slice(0, 300))
      const list = spokenTokens(o.who)
      hit = list.length ? { start: list[Math.floor(list.length / 2)].word.start, end: list[Math.floor(list.length / 2)].word.end } : { start: 0, end: 0 }
    } else if (!hits[nth - 1]) {
      console.warn('FW.at("' + query + '"): used the closest spoken words "' + (hit.text || "") + '".')
    }
    let t = m && m[2] === "end" ? hit.end : hit.start
    if (m && m[4]) t += (m[4] === "-" ? -1 : 1) * Number(m[5])
    return Math.max(0, t)
  }
  /** FW.on("two people", t => FW.focus("#pair", t)): runs your code with the time those words are spoken. */
  FW.on = function (query, make, o = {}) { make(FW.at(query, o), FW.find(String(query).replace(/[:@+-].*$/, ""), o)[0]); return FW }
  /** The words written as *word* in project.json, in order: [{ text, start, end }]. Good beats to cut or move on. */
  FW.keywords = function (who) {
    const out = []
    for (const line of FW.lines || []) if (!who || line.who === who) for (const w of line.words || []) if (w.key) out.push(w)
    return out
  }
  const T = (at) => (typeof at === "string" ? FW.at(at) : at)
  FW.time = T

  // ------------------------------------------------------------ math & easing
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v))
  const lerp = (a, b, p) => a + (b - a) * p
  FW.clamp = clamp
  FW.lerp = lerp
  function bezier(x1, y1, x2, y2) {
    const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx
    const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by
    const sx = (t) => ((ax * t + bx) * t + cx) * t
    const sy = (t) => ((ay * t + by) * t + cy) * t
    const dx = (t) => (3 * ax * t + 2 * bx) * t + cx
    return (x) => {
      let t = x
      for (let i = 0; i < 8; i++) {
        const err = sx(t) - x
        if (Math.abs(err) < 1e-6) break
        const d = dx(t)
        if (Math.abs(d) < 1e-6) break
        t = t - err / d
      }
      return sy(clamp(t))
    }
  }
  function spring(stiffness = 170, damping = 26, mass = 1) {
    const w0 = Math.sqrt(stiffness / mass)
    const zeta = damping / (2 * Math.sqrt(stiffness * mass))
    return (p) => {
      const t = p * 1.6 // the spring settles over the tween length
      if (zeta < 1) {
        const wd = w0 * Math.sqrt(1 - zeta * zeta)
        return 1 - Math.exp(-zeta * w0 * t) * (Math.cos(wd * t) + (zeta * w0 / wd) * Math.sin(wd * t))
      }
      return 1 - Math.exp(-w0 * t) * (1 + w0 * t)
    }
  }
  const E = {
    linear: (p) => p,
    in: (p) => p * p * p,
    out: (p) => 1 - Math.pow(1 - p, 3),
    inOut: (p) => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2),
    inQuad: (p) => p * p,
    outQuad: (p) => 1 - (1 - p) * (1 - p),
    inOutQuad: (p) => (p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2),
    outQuart: (p) => 1 - Math.pow(1 - p, 4),
    outCubic: (p) => 1 - Math.pow(1 - p, 3),
    inOutCubic: (p) => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2),
    inOutQuart: (p) => (p < 0.5 ? 8 * p ** 4 : 1 - Math.pow(-2 * p + 2, 4) / 2),
    outExpo: (p) => (p === 1 ? 1 : 1 - Math.pow(2, -10 * p)),
    inOutExpo: (p) => (p === 0 ? 0 : p === 1 ? 1 : p < 0.5 ? Math.pow(2, 20 * p - 10) / 2 : (2 - Math.pow(2, -20 * p + 10)) / 2),
    inOutSine: (p) => -(Math.cos(Math.PI * p) - 1) / 2,
    outSine: (p) => Math.sin((p * Math.PI) / 2),
    outBack: (p) => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(p - 1, 3) + c1 * Math.pow(p - 1, 2) },
    inBack: (p) => { const c1 = 1.70158; return (c1 + 1) * p * p * p - c1 * p * p },
    inOutBack: (p) => { const c2 = 1.70158 * 1.525; return p < 0.5 ? (Math.pow(2 * p, 2) * ((c2 + 1) * 2 * p - c2)) / 2 : (Math.pow(2 * p - 2, 2) * ((c2 + 1) * (p * 2 - 2) + c2) + 2) / 2 },
    outElastic: (p) => (p === 0 ? 0 : p === 1 ? 1 : Math.pow(2, -10 * p) * Math.sin((p * 10 - 0.75) * ((2 * Math.PI) / 3)) + 1),
    outBounce: (p) => {
      const n1 = 7.5625, d1 = 2.75
      if (p < 1 / d1) return n1 * p * p
      if (p < 2 / d1) return n1 * (p -= 1.5 / d1) * p + 0.75
      if (p < 2.5 / d1) return n1 * (p -= 2.25 / d1) * p + 0.9375
      return n1 * (p -= 2.625 / d1) * p + 0.984375
    },
    smooth: bezier(0.45, 0, 0.2, 1),
    snappy: bezier(0.2, 0.9, 0.1, 1),
    anticipate: bezier(0.6, -0.28, 0.3, 1.3),
    bezier,
    spring: (s, d, m) => spring(s, d, m),
  }
  E.springy = spring(180, 14)
  E.soft = spring(120, 20)
  FW.ease = E
  function easeOf(name) {
    if (typeof name === "function") return name
    if (Array.isArray(name)) return bezier(...name)
    return E[name || "smooth"] || E.smooth
  }
  FW.progress = (t, at, dur, ease) => easeOf(ease)(clamp(dur > 0 ? (t - at) / dur : t >= at ? 1 : 0))
  FW.map = (t, at, dur, from, to, ease) => lerp(from, to, FW.progress(t, at, dur, ease))

  // smooth deterministic noise
  function hash(n) {
    const s = Math.sin(n * 127.1 + 311.7) * 43758.5453
    return s - Math.floor(s)
  }
  FW.random = (i, seed = 1) => hash(i * 13.37 + seed * 7.13)
  FW.noise = (x, seed = 0) => {
    const i = Math.floor(x), f = x - i
    const u = f * f * (3 - 2 * f)
    return lerp(hash(i + seed * 101), hash(i + 1 + seed * 101), u) * 2 - 1
  }
  FW.wiggle = (t, freq = 1, amount = 10, seed = 0) => (FW.noise(t * freq, seed) + 0.5 * FW.noise(t * freq * 2.1, seed + 3)) * amount / 1.5

  // ------------------------------------------------------------ values
  const NUM = /-?\d*\.?\d+(?:e[-+]?\d+)?/gi
  function hexToRgb(text) {
    return String(text).replace(/#([0-9a-f]{3,8})\b/gi, (all, hex) => {
      if (hex.length === 3 || hex.length === 4) hex = hex.split("").map((c) => c + c).join("")
      const r = parseInt(hex.slice(0, 2), 16), g = parseInt(hex.slice(2, 4), 16), b = parseInt(hex.slice(4, 6), 16)
      const a = hex.length === 8 ? parseInt(hex.slice(6, 8), 16) / 255 : 1
      return "rgba(" + r + "," + g + "," + b + "," + a + ")"
    })
  }
  function mix(a, b, p) {
    if (typeof a === "number" && typeof b === "number") return lerp(a, b, p)
    if (a === undefined) return b
    if (b === undefined) return a
    const sa = hexToRgb(a), sb = hexToRgb(b)
    const na = sa.match(NUM) || [], nb = sb.match(NUM) || []
    if (na.length !== nb.length || sa.replace(NUM, "#") !== sb.replace(NUM, "#")) return p < 0.5 ? a : b
    let i = 0
    return sb.replace(NUM, () => {
      const v = lerp(parseFloat(na[i]), parseFloat(nb[i]), p)
      i++
      return String(Math.round(v * 1000) / 1000)
    })
  }
  FW.mix = mix

  // ------------------------------------------------------------ tweens
  const TRANSFORM = { x: 0, y: 0, z: 0, scale: 1, scaleX: 1, scaleY: 1, rotate: 0, rotateX: 0, rotateY: 0, skewX: 0, skewY: 0 }
  const FILTER = { blur: 0, brightness: 1, contrast: 1, saturate: 1, hue: 0, grayscale: 0, sepia: 0 }
  const tracks = new Map() // element -> { prop -> [segments] }
  const frameHooks = []
  const busy = [] // [from, to] stretches where something moves that the tracks do not show (counters, typing, particles, custom code)
  const markBusy = (a, b) => { if (isFinite(a)) busy.push([a, isFinite(b) ? b : 1e9]) }
  function resolve(target) {
    if (!target) return []
    if (typeof target === "string") return Array.from(document.querySelectorAll(target))
    if (target.length !== undefined && !(target instanceof Element)) return Array.from(target)
    return [target]
  }
  function track(el, prop) {
    if (!tracks.has(el)) tracks.set(el, {})
    const all = tracks.get(el)
    if (!all[prop]) all[prop] = []
    return all[prop]
  }
  function baseValue(el, prop) {
    if (prop in TRANSFORM) return TRANSFORM[prop]
    if (prop in FILTER) return FILTER[prop]
    if (prop === "opacity") return 1
    if (prop === "draw") return 1
    return undefined
  }
  /** FW.tween(target, { from: {...}, to: {...} }, at, dur, ease)  or  FW.tween(target, toProps, at, dur, ease)
      Props: x y z scale scaleX scaleY rotate rotateX rotateY skewX skewY opacity blur brightness contrast saturate hue
      grayscale draw (0-1 path draw-on), any CSS property (color, width, clipPath, borderRadius...), "--var", or "attr:name" for SVG attributes. */
  FW.tween = function (target, props, at = 0, dur = 1, ease = "smooth", isSet = false) {
    at = T(at)
    const els = resolve(target)
    const from = props.from || null
    const to = props.to || (props.from ? {} : props)
    els.forEach((el) => {
      const keys = new Set([...Object.keys(to), ...Object.keys(from || {})])
      keys.forEach((prop) => {
        if (prop === "from" || prop === "to") return
        const list = track(el, prop)
        list.push({ at, dur, ease: easeOf(ease), from: from && prop in from ? from[prop] : undefined, to: prop in to ? to[prop] : undefined, order: list.length, isSet })
        list.sort((a, b) => a.at - b.at || a.order - b.order)
      })
    })
    return FW
  }
  FW.to = (target, props, at, dur, ease) => FW.tween(target, props, at, dur, ease)
  FW.from = (target, props, at, dur, ease) => {
    const to = {}
    for (const key in props) to[key] = undefined
    return FW.tween(target, { from: props, to }, at, dur, ease)
  }
  FW.fromTo = (target, from, to, at, dur, ease) => FW.tween(target, { from, to }, at, dur, ease)
  FW.set = (target, props, at = 0) => { at = T(at); return FW.tween(target, { from: props, to: props }, at, 0, "linear", at > 0) }
  /** FW.keys(target, [{ t: 0, x: 0, opacity: 0 }, { t: 1, x: 200, ease: "outBack" }, ...]) */
  FW.keys = function (target, keyframes) {
    const list = keyframes.map((k) => Object.assign({}, k, { t: T(k.t) })).sort((a, b) => a.t - b.t)
    for (let i = 0; i < list.length; i++) {
      const key = list[i]
      const props = Object.assign({}, key)
      delete props.t
      delete props.ease
      if (i === 0) FW.set(target, props, key.t)
      else {
        const prev = Object.assign({}, list[i - 1])
        delete prev.t
        delete prev.ease
        const from = {}
        for (const k in props) if (k in prev) from[k] = prev[k]
        FW.tween(target, { from, to: props }, list[i - 1].t, key.t - list[i - 1].t, key.ease || "smooth")
      }
    }
    return FW
  }
  /** FW.stagger(targets, at, gap, (el, at, index) => FW.tween(el, ..., at, ...)) */
  FW.stagger = function (target, at, gap, make) {
    at = T(at)
    resolve(target).forEach((el, index) => make(el, at + index * gap, index))
    return FW
  }
  FW.onFrame = (callback) => { frameHooks.push(callback); return FW }

  function valueAt(el, prop, list, t) {
    let value
    let started = false
    for (const seg of list) {
      if (seg.at > t) {
        if (!started) {
          value = seg.from !== undefined && !seg.isSet ? seg.from : value
          if (value === undefined) value = currentBase(el, prop)
        }
        break
      }
      started = true
      const start = seg.from !== undefined ? seg.from : value !== undefined ? value : currentBase(el, prop)
      const end = seg.to !== undefined ? seg.to : currentBase(el, prop)
      const p = seg.dur > 0 ? seg.ease(clamp((t - seg.at) / seg.dur)) : 1
      value = p >= 1 ? end : mix(start, end, p)
    }
    return value
  }
  function currentBase(el, prop) {
    if (!el.__fwBase) el.__fwBase = {}
    if (!(prop in el.__fwBase)) {
      let v = baseValue(el, prop)
      if (v === undefined) {
        if (prop.startsWith("attr:")) v = el.getAttribute(prop.slice(5))
        else if (prop.startsWith("--")) v = getComputedStyle(el).getPropertyValue(prop).trim()
        else v = getComputedStyle(el)[prop]
        if (v !== undefined && v !== null && v !== "" && !isNaN(Number(v))) v = Number(v)
      }
      el.__fwBase[prop] = v
    }
    return el.__fwBase[prop]
  }
  const PX = new Set(["x", "y", "z", "width", "height", "left", "top", "right", "bottom", "borderRadius", "fontSize", "letterSpacing", "blur", "strokeWidth"])
  function apply(el, values) {
    let transform = ""
    const has = (k) => values[k] !== undefined
    if (["x", "y", "z", "scale", "scaleX", "scaleY", "rotate", "rotateX", "rotateY", "skewX", "skewY"].some(has)) {
      const v = (k) => (has(k) ? values[k] : TRANSFORM[k])
      transform = "translate3d(" + v("x") + "px," + v("y") + "px," + v("z") + "px)"
      if (has("rotateX") || has("rotateY")) transform = "perspective(1200px) " + transform + " rotateX(" + v("rotateX") + "deg) rotateY(" + v("rotateY") + "deg)"
      transform += " rotate(" + v("rotate") + "deg) skew(" + v("skewX") + "deg," + v("skewY") + "deg) scale(" + v("scale") * v("scaleX") + "," + v("scale") * v("scaleY") + ")"
      el.style.transform = transform
    }
    if (Object.keys(FILTER).some(has)) {
      const v = (k) => (has(k) ? values[k] : FILTER[k])
      el.style.filter = "blur(" + v("blur") + "px) brightness(" + v("brightness") + ") contrast(" + v("contrast") + ") saturate(" + v("saturate") + ") hue-rotate(" + v("hue") + "deg) grayscale(" + v("grayscale") + ") sepia(" + v("sepia") + ")"
    }
    for (const prop in values) {
      if (prop in TRANSFORM || prop in FILTER) continue
      const value = values[prop]
      if (value === undefined) continue
      if (prop === "draw") drawValue(el, value)
      else if (prop === "text") el.textContent = value
      else if (prop.startsWith("attr:")) el.setAttribute(prop.slice(5), value)
      else if (prop.startsWith("--")) el.style.setProperty(prop, typeof value === "number" ? String(value) : value)
      else el.style[prop] = typeof value === "number" && PX.has(prop) ? value + "px" : value
    }
  }
  function drawValue(el, p) {
    if (!el.__fwLength) {
      try { el.__fwLength = el.getTotalLength() } catch (problem) { el.__fwLength = 1000 }
    }
    el.style.strokeDasharray = el.__fwLength
    el.style.strokeDashoffset = el.__fwLength * (1 - clamp(p))
  }
  /** FW.draw(pathOrSvgChildren, at, dur, ease): draws strokes on, like a pen. */
  FW.draw = (target, at = 0, dur = 1, ease = "inOut") => FW.fromTo(target, { draw: 0 }, { draw: 1 }, at, dur, ease)

  // ------------------------------------------------------------ camera
  /** FW.camera(stage, [{ t: 0, x: 0, y: 0, zoom: 1, rotate: 0 }, ...]).  Children with data-depth="0.3" move less (parallax).
      Depth 1 = moves with the camera; 0 = fixed (sky); >1 = foreground that moves faster. */
  FW.camera = function (stage, keys = []) {
    const root = resolve(stage)[0]
    if (!root) return FW
    const fresh = !root.__fwCam
    if (fresh) root.__fwCam = []
    const list = root.__fwCam
    for (const key of keys) list.push(Object.assign({}, key, { t: T(key.t) }))
    list.sort((a, b) => a.t - b.t)
    if (!fresh) return FW
    const cam = { x: 0, y: 0, zoom: 1, rotate: 0, shake: 0 }
    frameHooks.push((t) => {
      let k = list[0] || { t: 0 }
      const now = Object.assign({}, cam)
      for (let i = 0; i < list.length; i++) {
        const key = list[i]
        if (i === 0) { Object.assign(now, key); continue }
        const prev = list[i - 1]
        if (t <= prev.t) break
        const p = easeOf(key.ease || "inOut")(clamp((t - prev.t) / (key.t - prev.t || 1)))
        for (const name of ["x", "y", "zoom", "rotate", "shake"]) {
          const a = prev[name] !== undefined ? prev[name] : now[name]
          const b = key[name] !== undefined ? key[name] : a
          now[name] = lerp(a, b, p)
        }
        k = key
      }
      for (const d of root.__fwDrift || []) {
        const f = lerp(1, d.amount, FW.progress(t, d.at, d.dur, d.ease))
        now.zoom *= f; now.x *= f; now.y *= f
      }
      const sx = now.shake ? FW.wiggle(t, 9, now.shake, 1) : 0
      const sy = now.shake ? FW.wiggle(t, 9, now.shake, 2) : 0
      const layers = root.querySelectorAll(":scope > [data-depth]")
      const targets = layers.length ? layers : [root]
      for (const layer of targets) {
        if (layer !== root && !layer.__fwBox) {
          // A depth layer written as a plain block has no size and sits in the page flow, so the camera
          // scales and shifts an empty box and everything inside it drifts off screen. Give it the stage's box.
          layer.__fwBox = true
          if (getComputedStyle(layer).position === "static") {
            layer.style.position = "absolute"
            layer.style.left = "0px"
            layer.style.top = "0px"
            if (!layer.style.width) layer.style.width = "100%"
            if (!layer.style.height) layer.style.height = "100%"
          }
        }
        const depth = layer === root ? 1 : parseFloat(layer.getAttribute("data-depth"))
        const zoom = 1 + (now.zoom - 1) * depth
        const x = (-now.x + sx) * depth, y = (-now.y + sy) * depth
        layer.style.transformOrigin = "50% 50%"
        layer.style.transform = "translate(" + x + "px," + y + "px) scale(" + zoom + ") rotate(" + now.rotate * depth + "deg)"
      }
    })
    return FW
  }

  // ------------------------------------------------------------ shots (camera moves on cue)
  function stageOf(o) {
    return resolve(o.stage || "#stage")[0] || document.body.firstElementChild || document.body
  }
  function camAt(root, t) {
    const now = { x: 0, y: 0, zoom: 1, rotate: 0 }
    const list = root.__fwCam || []
    for (let i = 0; i < list.length; i++) {
      const key = list[i]
      if (i === 0 || key.t <= t) {
        const prev = list[i - 1]
        const p = i === 0 ? 1 : easeOf(key.ease || "inOut")(clamp((t - prev.t) / (key.t - prev.t || 1)))
        for (const name of ["x", "y", "zoom", "rotate"]) if (key[name] !== undefined) now[name] = lerp(now[name], key[name], p)
      } else break
    }
    return now
  }
  function addShot(root, at, dur, to, ease) {
    const from = camAt(root, at)
    FW.camera(root, [Object.assign({ t: at }, from), Object.assign({ t: at + Math.max(0.001, dur), ease: ease || "inOutCubic" }, to)])
  }
  /** FW.focus(target, at, { zoom, fill: 0.55, dur: 0.8, hold, ease, stage: "#stage" }): the camera flies to the element(s)
      and frames it ("only two survived" -> FW.focus("#two", "two")). target may also be { x, y, w, h } in scene pixels.
      hold: seconds to stay before easing back to the wide shot. */
  FW.focus = function (target, at, o = {}) {
    if (typeof o === "number") o = { dur: o }
    at = T(at)
    const root = stageOf(o)
    const dur = o.dur !== undefined ? o.dur : 0.8
    const sr = root.getBoundingClientRect()
    let box, depth = 1
    if (target && typeof target === "object" && !(target instanceof Element) && "x" in target) {
      box = { cx: target.x + (target.w || 0) / 2, cy: target.y + (target.h || 0) / 2, w: target.w || FW.width * 0.3, h: target.h || FW.height * 0.3 }
    } else {
      const els = resolve(target)
      const el = els[0]
      if (!el) { console.warn("FW.focus: nothing matches " + target + ", so the camera stays where it is."); return FW }
      const rects = els.map((e) => e.getBoundingClientRect())
      const left = Math.min(...rects.map((q) => q.left)), top = Math.min(...rects.map((q) => q.top))
      const r = { left, top, width: Math.max(...rects.map((q) => q.right)) - left, height: Math.max(...rects.map((q) => q.bottom)) - top }
      const k = (sr.width || FW.width) / FW.width
      box = { cx: (r.left + r.width / 2 - sr.left) / k, cy: (r.top + r.height / 2 - sr.top) / k, w: r.width / k, h: r.height / k }
      let layer = el
      while (layer && layer.parentElement && layer.parentElement !== root) layer = layer.parentElement
      if (layer && layer !== root && layer.hasAttribute && layer.hasAttribute("data-depth")) depth = parseFloat(layer.getAttribute("data-depth")) || 1
    }
    const fill = o.fill || 0.55
    const zoom = o.zoom || clamp(Math.min(FW.width * fill / Math.max(box.w, 1), FW.height * fill / Math.max(box.h, 1)), 1.15, 4)
    const ze = 1 + (zoom - 1) * depth
    const x = ze * (box.cx - FW.width / 2) / depth + (o.x || 0), y = ze * (box.cy - FW.height / 2) / depth + (o.y || 0)
    addShot(root, at, dur, { x, y, zoom, rotate: o.rotate || 0 }, o.ease)
    if (o.hold !== undefined) addShot(root, at + dur + o.hold, o.back || 0.7, { x: 0, y: 0, zoom: 1, rotate: 0 }, o.ease)
    return FW
  }
  /** FW.wide(at, dur): back to the full frame. */
  FW.wide = function (at, dur = 0.7, o = {}) { addShot(stageOf(o), T(at), dur, { x: 0, y: 0, zoom: 1, rotate: 0 }, o.ease); return FW }
  /** FW.push(at, dur, amount): a slow push-in on top of every other camera move (1.12 = 12% closer; < 1 pulls out). */
  FW.push = function (at, dur = 2, amount = 1.12, o = {}) {
    const root = stageOf(o)
    if (!root.__fwCam) FW.camera(root, [{ t: 0 }])
    ;(root.__fwDrift = root.__fwDrift || []).push({ at: T(at), dur, amount, ease: o.ease || "linear" })
    return FW
  }
  /** FW.shake(at, dur, amount): an impact shake (a slam, a crash, "NO."). */
  FW.shake = function (at, dur = 0.35, amount = 18, o = {}) {
    at = T(at)
    FW.camera(stageOf(o), [{ t: Math.max(0, at - 0.001), shake: 0 }, { t: at, shake: amount, ease: "linear" }, { t: at + dur, shake: 0, ease: "out" }])
    return FW
  }

  // ------------------------------------------------------------ entrances and exits on cue
  const ENTER = {
    fade: [{ opacity: 0 }, { opacity: 1 }, "out"],
    pop: [{ opacity: 0, scale: 0.4 }, { opacity: 1, scale: 1 }, "outBack"],
    slam: [{ opacity: 0, scale: 2.2, blur: 12 }, { opacity: 1, scale: 1, blur: 0 }, "outQuart"],
    stamp: [{ opacity: 0, scale: 2.6, rotate: -14 }, { opacity: 1, scale: 1, rotate: -4 }, "outBack"],
    rise: [{ opacity: 0, y: 80 }, { opacity: 1, y: 0 }, "outCubic"],
    drop: [{ opacity: 0, y: -160 }, { opacity: 1, y: 0 }, "outBounce"],
    left: [{ opacity: 0, x: -260 }, { opacity: 1, x: 0 }, "outCubic"],
    right: [{ opacity: 0, x: 260 }, { opacity: 1, x: 0 }, "outCubic"],
    blur: [{ opacity: 0, blur: 24, scale: 1.08 }, { opacity: 1, blur: 0, scale: 1 }, "out"],
    zoom: [{ opacity: 0, scale: 0.05 }, { opacity: 1, scale: 1 }, "outExpo"],
    flip: [{ opacity: 0, rotateY: -90 }, { opacity: 1, rotateY: 0 }, "outBack"],
    glow: [{ opacity: 0, brightness: 3, blur: 8 }, { opacity: 1, brightness: 1, blur: 0 }, "out"],
  }
  FW.entrances = Object.keys(ENTER)
  /** FW.enter(el, at, "pop" | "slam" | "stamp" | "rise" | "drop" | "left" | "right" | "blur" | "zoom" | "flip" | "glow" | "fade", dur)
      at may be a word: FW.enter("#no", "no", "slam"). Several elements get a 0.06 s stagger. */
  FW.enter = function (target, at, kind = "pop", dur, gap = 0.06, more) {
    // forgiving about argument order: an easing name or a second kind where the gap goes
    let ease
    if (typeof gap === "string") { if (ENTER[gap] && !ENTER[kind]) kind = gap; else ease = gap; gap = typeof more === "number" ? more : 0.06 }
    if (!ENTER[kind]) console.warn('FW.enter: unknown kind "' + kind + '", using "pop". Kinds: ' + FW.entrances.join(", "))
    const e = ENTER[kind] || ENTER.pop
    FW.stagger(target, T(at), Number(gap) || 0, (el, t) => FW.fromTo(el, e[0], e[1], t, dur || (kind === "drop" ? 0.8 : 0.5), ease || e[2]))
    return FW
  }
  /** FW.exit(el, at, kind, dur): the reverse of FW.enter. */
  FW.exit = function (target, at, kind = "fade", dur = 0.35, gap = 0) {
    const e = ENTER[kind] || ENTER.fade
    FW.stagger(target, T(at), gap, (el, t) => FW.fromTo(el, e[1], e[0], t, dur, "in"))
    return FW
  }

  // ------------------------------------------------------------ text
  /** FW.split(el, "words" | "chars" | "lines") -> array of spans. Use "words" for Persian/Arabic (letters must stay joined). */
  FW.split = function (target, by = "words") {
    const el = resolve(target)[0]
    if (!el) return []
    const text = el.textContent
    el.textContent = ""
    const rtl = /[֐-ࣿ]/.test(text)
    if (by === "chars" && rtl) by = "words"
    const parts = by === "chars" ? Array.from(text) : text.split(/(\s+)/)
    const spans = []
    for (const part of parts) {
      if (/^\s+$/.test(part)) { el.appendChild(document.createTextNode(part)); continue }
      if (!part) continue
      const span = document.createElement("span")
      span.textContent = part
      span.style.display = "inline-block"
      span.style.whiteSpace = "pre"
      el.appendChild(span)
      spans.push(span)
    }
    return spans
  }
  FW.typewriter = function (target, at = 0, perSecond = 18, caret = true) {
    at = T(at)
    resolve(target).forEach((el) => markBusy(at, at + (el.textContent || "").length / perSecond))
    const el = resolve(target)[0]
    if (!el) return FW
    const full = el.textContent
    const chars = Array.from(full)
    frameHooks.push((t) => {
      const n = Math.floor(clamp((t - at) * perSecond, 0, chars.length))
      const blink = caret && (n < chars.length || Math.floor(t * 2) % 2 === 0)
      el.textContent = chars.slice(0, n).join("") + (caret && blink && t >= at ? "▍" : "")
    })
    return FW
  }
  const FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
  FW.persianDigits = (text) => String(text).replace(/\d/g, (d) => FA_DIGITS[+d])
  /** FW.count(el, from, to, at, dur, { decimals, prefix, suffix, persian, ease, separator }) */
  FW.count = function (target, from, to, at = 0, dur = 1.5, options = {}) {
    at = T(at)
    markBusy(at, at + dur)
    const el = resolve(target)[0]
    if (!el) return FW
    const persian = options.persian !== undefined ? options.persian : scene.language === "fa"
    frameHooks.push((t) => {
      const v = lerp(from, to, FW.progress(t, at, dur, options.ease || "out"))
      let text = v.toFixed(options.decimals || 0)
      if (options.separator !== false) text = text.replace(/\B(?=(\d{3})+(?!\d))/g, persian ? "٬" : ",")
      text = (options.prefix || "") + text + (options.suffix || "")
      el.textContent = persian ? FW.persianDigits(text) : text
    })
    return FW
  }

  // ------------------------------------------------------------ particles
  /** FW.particles(canvas, { kind: "snow"|"confetti"|"sparkle"|"dust"|"bubbles"|"rain"|"leaves"|"stars", count, color, colors, size, speed, wind, seed, from, to })
      Drawn on a <canvas> that fills its box. Positions are computed from time, so frames are exact. */
  FW.particles = function (target, options = {}) {
    let canvas = resolve(target)[0]
    if (!canvas) return FW
    if (!canvas.getContext) {
      // given a container (often "#stage"): lay a full-size canvas over it instead of failing the whole scene
      const layer = document.createElement("canvas")
      layer.style.cssText = "position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;z-index:" + (options.z || 5)
      layer.width = FW.width
      layer.height = FW.height
      if (getComputedStyle(canvas).position === "static") canvas.style.position = "relative"
      canvas.appendChild(layer)
      canvas = layer
    }
    const kind = options.kind || "dust"
    const count = options.count || 80
    const colors = options.colors || [options.color || (kind === "rain" ? "rgba(180,200,255,.6)" : "#ffffff")]
    const size = options.size || (kind === "confetti" ? 10 : kind === "rain" ? 2 : kind === "leaves" ? 14 : 4)
    const speed = options.speed || 1
    const wind = options.wind || 0
    const seed = options.seed || 1
    const from = T(options.from || 0)
    const to = options.to === undefined ? 1e9 : T(options.to)
    frameHooks.push((t) => {
      const w = canvas.clientWidth || canvas.width, h = canvas.clientHeight || canvas.height
      if (canvas.width !== w * devicePixelRatio) { canvas.width = w * devicePixelRatio; canvas.height = h * devicePixelRatio }
      const ctx = canvas.getContext("2d")
      ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0)
      ctx.clearRect(0, 0, w, h)
      if (t < from || t > to) return
      const life = t - from
      const fadeIn = clamp(life / 0.6)
      for (let i = 0; i < count; i++) {
        const r1 = FW.random(i, seed), r2 = FW.random(i + 500, seed), r3 = FW.random(i + 1000, seed), r4 = FW.random(i + 1500, seed)
        const s = size * (0.5 + r3)
        const color = colors[i % colors.length]
        ctx.globalAlpha = fadeIn
        let x, y
        if (kind === "snow" || kind === "confetti" || kind === "leaves" || kind === "rain") {
          const fall = (kind === "rain" ? 900 : kind === "snow" ? 70 : 160) * speed * (0.6 + r2)
          y = ((r1 * (h + 100) + life * fall) % (h + 100)) - 50
          x = r4 * w + Math.sin(life * (1 + r2) + i) * (kind === "rain" ? 0 : 30) + wind * life * 40
          x = ((x % (w + 60)) + w + 60) % (w + 60) - 30
          ctx.fillStyle = color
          ctx.strokeStyle = color
          if (kind === "rain") { ctx.lineWidth = s * 0.6; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + wind * 4, y + s * 12); ctx.stroke() }
          else if (kind === "snow") { ctx.beginPath(); ctx.arc(x, y, s / 2, 0, Math.PI * 2); ctx.fill() }
          else {
            ctx.save(); ctx.translate(x, y); ctx.rotate(life * (2 + r3 * 4) + i)
            if (kind === "leaves") { ctx.beginPath(); ctx.ellipse(0, 0, s, s * 0.45, 0, 0, Math.PI * 2); ctx.fill() }
            else { ctx.scale(1, Math.cos(life * 6 + i)); ctx.fillRect(-s / 2, -s / 4, s, s / 2) }
            ctx.restore()
          }
        } else if (kind === "bubbles") {
          const rise = 60 * speed * (0.5 + r2)
          y = h + 40 - ((r1 * (h + 80) + life * rise) % (h + 80))
          x = r4 * w + Math.sin(life * 1.5 + i) * 20
          ctx.strokeStyle = color; ctx.lineWidth = 1.5
          ctx.beginPath(); ctx.arc(x, y, s * 2, 0, Math.PI * 2); ctx.stroke()
        } else {
          // dust, sparkle, stars: float and twinkle in place
          x = r4 * w + FW.wiggle(life * 0.2 * speed, 1, 40, i)
          y = r1 * h + FW.wiggle(life * 0.2 * speed, 1, 40, i + 99)
          const tw = kind === "dust" ? 0.5 + 0.5 * r2 : 0.5 + 0.5 * Math.sin(life * (2 + r2 * 4) + i)
          ctx.globalAlpha = fadeIn * tw
          ctx.fillStyle = color
          if (kind === "sparkle") {
            ctx.save(); ctx.translate(x, y); ctx.rotate(Math.PI / 4)
            ctx.fillRect(-s * 1.5, -s * 0.2, s * 3, s * 0.4); ctx.fillRect(-s * 0.2, -s * 1.5, s * 0.4, s * 3)
            ctx.restore()
          } else { ctx.beginPath(); ctx.arc(x, y, s / 2, 0, Math.PI * 2); ctx.fill() }
        }
      }
      ctx.globalAlpha = 1
    })
    return FW
  }

  // ------------------------------------------------------------ HUD (one overlay shared by every scene)
  /** FW.hud: this scene's HUD values (project.json "hud" on each scene, carried forward), FW.hudPrev: the previous scene's.
      In the HUD file (project.json "hud": {"file": "scenes/hud.html"}): <b data-hud="age"></b> shows a value,
      <b data-hud-count="money"></b> counts from the previous scene's number to this one's. */
  FW.hud = scene.hud || {}
  FW.hudPrev = scene.hudPrev || {}
  FW.__bindHud = function (root) {
    root.querySelectorAll("[data-hud]").forEach((el) => {
      const key = el.getAttribute("data-hud")
      if (FW.hud[key] !== undefined) el.textContent = FW.hud[key]
      if (FW.hudPrev[key] !== undefined && FW.hudPrev[key] !== FW.hud[key]) FW.enter(el, 0.15, el.getAttribute("data-hud-enter") || "pop", 0.4)
    })
    root.querySelectorAll("[data-hud-count]").forEach((el) => {
      const key = el.getAttribute("data-hud-count")
      const now = FW.hud[key]
      if (now === undefined) return
      const text = String(now)
      const parse = (v) => {
        const str = String(v).replace(/[۰-۹]/g, (d) => "۰۱۲۳۴۵۶۷۸۹".indexOf(d))
        const m = /^(.*?)([\d][\d,٬.]*)(.*)$/.exec(str)
        if (!m) return null
        const neg = /[-−]/.test(m[1])
        const n = Number(m[2].replace(/[,٬]/g, ""))
        return { value: neg ? -n : n, prefix: m[1].replace(/[-−]/g, ""), suffix: m[3], decimals: (m[2].split(".")[1] || "").length, sep: /[,٬]/.test(m[2]) }
      }
      const a = parse(FW.hudPrev[key]), b = parse(text)
      if (!a || !b || a.value === b.value || a.prefix !== b.prefix || a.suffix !== b.suffix) { el.textContent = text; return }
      const at = Number(el.getAttribute("data-hud-at") || 0.2), dur = Number(el.getAttribute("data-hud-dur") || 1.1)
      const persian = /[۰-۹]/.test(text)
      FW.onFrame((t) => {
        const v = lerp(a.value, b.value, FW.progress(t, at, dur, "out"))
        let digits = Math.abs(v).toFixed(b.decimals)
        if (b.sep) digits = digits.replace(/\B(?=(\d{3})+(?!\d))/g, persian ? "٬" : ",")
        const out = (v < 0 ? "-" : "") + b.prefix + digits + b.suffix
        el.textContent = persian ? FW.persianDigits(out) : out
      })
      const num = (v) => (parse(v) || { value: 0 }).value
      const before = FW.hudPrev[key]
      if (num(text) < num(before)) FW.fromTo(el, { color: "#ff5a5a" }, { color: getComputedStyle(el).color }, 0.2, 1.6)
    })
  }

  // ------------------------------------------------------------ activity (used by the video checks)
  /** Stretches where FW itself moves something (tweens, keys, camera moves, counters, typing, clips). Ambient particles,
      custom FW.onFrame code and the automatic camera life are not counted: the video check looks at the pixels there. */
  FW.__activity = function () {
    const spans = busy.slice()
    // a beat is a change a viewer notices: a gentle 15 px bob or a slow 0.1 fade is ambience, not a beat
    const floor = { x: 40, y: 40, rotate: 15, scale: 0.12, scaleX: 0.12, scaleY: 0.12, opacity: 0.35, blur: 4, brightness: 0.3, skewX: 10, skewY: 10 }
    const rest = { scale: 1, scaleX: 1, scaleY: 1, opacity: 1, brightness: 1 }
    for (const [, props] of tracks) for (const prop in props) {
      let last = rest[prop] !== undefined ? rest[prop] : 0
      for (const seg of props[prop]) {
        const a = seg.from !== undefined ? seg.from : last
        const b = seg.to !== undefined ? seg.to : a
        last = b
        if (!(seg.dur > 0)) continue
        const na = parseFloat(a), nb = parseFloat(b)
        const change = Math.abs(nb - na)
        // big enough, and quick enough to read as a move (a 20 s crawl is a drift)
        const big = floor[prop] === undefined || isNaN(na) || isNaN(nb) || (change >= floor[prop] && (seg.dur <= 4 || change >= 3 * floor[prop]))
        if (big) spans.push([seg.at, seg.at + seg.dur])
      }
    }
    document.querySelectorAll("*").forEach((root) => {
      const list = root.__fwCam
      if (list) for (let i = 1; i < list.length; i++) {
        const a = list[i - 1], b = list[i]
        const d = (k, base) => Math.abs((b[k] !== undefined ? b[k] : a[k] !== undefined ? a[k] : base) - (a[k] !== undefined ? a[k] : base))
        // a shot change, not a slow drift: a clear zoom or pan done within 3 s, or a real shake
        const shot = (d("zoom", 1) >= 0.15 || d("x", 0) >= 150 || d("y", 0) >= 150 || d("rotate", 0) >= 10) && b.t - a.t <= 3
        if (shot || (a.shake || 0) >= 8 || (b.shake || 0) >= 8) spans.push([a.t, b.t])
      }
      for (const d of root.__fwDrift || []) if (!d.auto) spans.push([d.at, d.at + d.dur])
    })
    document.querySelectorAll("video[data-at]").forEach((v) => { const at = Number(v.getAttribute("data-at")); spans.push([at, v.__fw && v.__fw.end != null ? v.__fw.end : 1e9]) })
    return spans.filter((x) => x[1] > x[0]).sort((a, b) => a[0] - b[0])
  }
  /** Automatic camera life: a slow push across the scene and a small punch on every *keyword*, so no second is frozen.
      Off with project.json "auto_motion": false or "static": true on a scene. */
  FW.__autoMotion = function () {
    if (scene.autoMotion === false) return
    const root = document.querySelector("#stage") || document.body.firstElementChild
    if (!root || root.id === "fw-hud") return
    const length = scene.duration || FW.duration || 6
    if (!root.__fwCam) FW.camera(root, [{ t: 0 }])
    const drift = root.__fwDrift = root.__fwDrift || []
    drift.push({ at: 0, dur: length, amount: 1.045, ease: "linear", auto: true })
    for (const w of FW.keywords()) {
      drift.push({ at: w.start, dur: 0.12, amount: 1.035, ease: "out", auto: true })
      drift.push({ at: w.start + 0.12, dur: 0.6, amount: 1 / 1.035, ease: "inOut", auto: true })
    }
  }

  // ------------------------------------------------------------ frame loop (called by the clock)
  FW.__frame = function (t) {
    FW.t = t
    for (const [el, props] of tracks) {
      const values = {}
      for (const prop in props) values[prop] = valueAt(el, prop, props[prop], t)
      apply(el, values)
    }
    for (const hook of frameHooks) {
      try { hook(t) } catch (problem) { console.error(problem); throw problem }
    }
  }

  // ------------------------------------------------------------ video clips (editing real footage)
  FW.__audio = []
  const LOOKS = {
    none: "",
    natural: "contrast(1.04) saturate(1.06)",
    warm: "sepia(.12) saturate(1.18) contrast(1.06) brightness(1.03)",
    cool: "saturate(1.05) contrast(1.06) hue-rotate(-6deg) brightness(1.02)",
    film: "contrast(1.12) saturate(.88) sepia(.08) brightness(.98)",
    cinematic: "contrast(1.18) saturate(1.1) brightness(.95)",
    vivid: "saturate(1.4) contrast(1.1)",
    moody: "contrast(1.2) saturate(.75) brightness(.9)",
    bw: "grayscale(1) contrast(1.2)",
    vintage: "sepia(.35) contrast(1.05) saturate(.9) brightness(1.05)",
  }
  /** FW.clip(parent, { src, from, to, at, speed, fit: "cover"|"contain", focus: [x, y] (0-1), look, volume, audio, clean, captions })
      Places a piece of a real video in the scene, exactly in sync. Returns the <video> element: tween it like anything else
      (punch-in zooms with scale, moves, masks with clipPath, picture-in-picture with width/height/borderRadius).
      Its sound (from-to, speed) is mixed into the final video; "clean" removes noise and evens the voice;
      captions come from the transcript of that file when there is one. */
  FW.clip = function (parent, o = {}) {
    const host = resolve(parent)[0]
    const video = document.createElement("video")
    video.src = o.src
    video.muted = true
    video.playsInline = true
    video.preload = "auto"
    const from = Number(o.from || 0), at = Number(o.at || 0), speed = Number(o.speed || 1)
    video.setAttribute("data-at", String(at))
    video.setAttribute("data-from", String(from))
    if (o.to !== undefined) video.setAttribute("data-to", String(o.to))
    video.playbackRate = speed
    const focus = o.focus || [0.5, 0.5]
    video.style.cssText = "position:absolute;inset:0;width:100%;height:100%;object-fit:" + (o.fit || "cover") + ";object-position:" + focus[0] * 100 + "% " + focus[1] * 100 + "%;" + (o.style || "")
    const look = LOOKS[o.look || "natural"]
    if (look) video.style.filter = look
    host.appendChild(video)
    FW.wait(new Promise((done) => {
      if (video.readyState >= 1) return done()
      video.addEventListener("loadedmetadata", done, { once: true })
      video.addEventListener("error", () => { console.error("Cannot load video " + o.src); done() }, { once: true })
    }))
    if (o.audio !== false) FW.__audio.push({ src: o.src, from, to: o.to === undefined ? null : Number(o.to), at, speed, volume: o.volume === undefined ? 1 : o.volume, clean: !!o.clean, captions: o.captions !== false })
    const end = o.to !== undefined ? at + (Number(o.to) - from) / speed : null
    if (end !== null && o.hold !== true) FW.set(video, { opacity: 0 }, end)
    if (at > 0) FW.set(video, { opacity: 0 }, 0).set(video, { opacity: 1 }, at)
    video.__fw = { from, to: o.to, at, speed, end }
    return video
  }
  /** FW.sequence(parent, src, ranges, { at, look, clean, focus, punch }) — jump cuts: plays [{from, to}, ...] back to back.
      punch: alternate a slight zoom (e.g. 1.08) on every other cut, the classic talking-head edit. Returns { clips, end }. */
  FW.sequence = function (parent, src, ranges, o = {}) {
    let t = o.at || 0
    const clips = []
    ranges.forEach((r, i) => {
      const clip = FW.clip(parent, Object.assign({}, o, { src, from: r.from, to: r.to, at: t, speed: r.speed || o.speed || 1 }))
      if (o.punch && i % 2 === 1) FW.set(clip, { scale: o.punch }, t)
      else FW.set(clip, { scale: 1 }, t)
      clips.push(clip)
      t += (r.to - r.from) / (r.speed || o.speed || 1)
    })
    return { clips, end: t }
  }
  FW.looks = Object.keys(LOOKS)

  // ------------------------------------------------------------ puppets (rig any character you draw)
  /** FW.puppet(svgGroup) rigs a character YOU drew. Mark parts in your SVG:
        <g data-part="armR" data-pivot="210 160"> ... </g>   (pivot = joint, in the same coordinates as the drawing)
      Parts can be nested (forearm inside arm). Special parts: eyes/eyeL/eyeR blink by themselves, "mouth" talks
      (either scales open, or shows children data-mouth="closed|open|wide" by loudness).
      const cat = FW.puppet("#cat")
      cat.keys("tail", [{t:0, rotate:-10}, {t:1, rotate:15}])        // keyframes per part: rotate x y scale scaleX scaleY
      cat.swing("legL", 0, 3, 25, 2.2)                                 // from, to, degrees, cycles per second, phase
      cat.move(0, 3, { x: 900, y: 0 })  cat.bob(4, 2)  cat.talk("cat")  cat.blink()  */
  FW.puppet = function (target) {
    const root = resolve(target)[0]
    if (!root) throw new Error("FW.puppet: element not found")
    const parts = {}
    root.querySelectorAll("[data-part]").forEach((el) => {
      const pivot = (el.getAttribute("data-pivot") || "0 0").split(/[ ,]+/).map(Number)
      parts[el.getAttribute("data-part")] = { el, pivot, keys: [], swings: [], base: el.getAttribute("transform") || "" }
    })
    const moves = [{ t: -1, x: 0, y: 0, scale: 1, flip: 1, dur: 0 }]
    const bobs = []
    const talks = []
    let blinking = true
    const p = { root, parts }
    function part(name) {
      if (!parts[name]) throw new Error("FW.puppet: no part named " + name + " (add data-part=\"" + name + "\")")
      return parts[name]
    }
    p.keys = (name, keys) => { part(name).keys = part(name).keys.concat(keys).sort((a, b) => a.t - b.t); return p }
    p.rotate = (name, at, dur, deg, ease = "smooth") => { part(name).keys.push({ t: at, rotate: undefined, __from: true }, { t: at + dur, rotate: deg, ease }); part(name).keys.sort((a, b) => a.t - b.t); return p }
    p.swing = (name, from, to, degrees = 20, speed = 2, phase = 0, prop = "rotate") => { part(name).swings.push({ from, to, degrees, speed, phase, prop }); return p }
    p.move = (at, dur, to, ease = "inOut") => { moves.push(Object.assign({ t: at, dur, ease }, to)); return p }
    p.bob = (amount = 4, speed = 1.8, from = 0, to = 1e9) => { bobs.push({ amount, speed, from, to }); return p }
    p.talk = (who) => {
      for (const line of FW.lines) if (!who || line.who === who) for (const w of (line.words && line.words.length ? line.words : [line])) talks.push({ t: w.start, end: w.end })
      return p
    }
    p.speak = (start, end) => { talks.push({ t: start, end }); return p }
    p.blink = (on = true) => { blinking = on; return p }
    function keyValue(keys, prop, t, fallback) {
      let value = fallback, prev = null
      for (const k of keys) {
        if (k[prop] === undefined && !k.__from) continue
        if (k.t <= t) { if (k[prop] !== undefined) value = k[prop]; prev = k; continue }
        if (k[prop] === undefined) break
        const start = prev ? prev.t : k.t
        const p0 = prev && prev[prop] !== undefined ? prev[prop] : value
        return lerp(p0, k[prop], easeOf(k.ease || "smooth")(clamp((t - start) / ((k.t - start) || 1))))
      }
      return value
    }
    FW.onFrame((t) => {
      let pos = { x: 0, y: 0, scale: 1, flip: 1 }
      for (const m of moves) {
        if (m.t > t) break
        const k = FW.progress(t, m.t, m.dur, m.ease)
        for (const key of ["x", "y", "scale"]) if (m[key] !== undefined) pos[key] = lerp(pos[key], m[key], k)
        if (m.flip !== undefined && t >= m.t) pos.flip = m.flip < 0 ? -1 : 1
      }
      let bob = 0
      for (const b of bobs) if (t >= b.from && t <= b.to) bob += Math.sin(t * b.speed * Math.PI * 2) * b.amount
      root.setAttribute("transform", "translate(" + pos.x.toFixed(2) + " " + (pos.y + bob).toFixed(2) + ") scale(" + (pos.scale * pos.flip).toFixed(4) + " " + pos.scale.toFixed(4) + ")")
      let open = 0
      for (const item of talks) if (t >= item.t && t <= item.end + 0.05) open = Math.max(open, (0.2 + 0.8 * Math.abs(Math.sin((t - item.t) * Math.PI * 4.2))) * clamp((t - item.t) / 0.05) * clamp((item.end + 0.05 - t) / 0.08))
      let lid = 0
      if (blinking) {
        let at = 0.9 + FW.random(0, 11) * 1.4, i = 1
        while (at < t + 1) { const d = t - at; if (d >= 0 && d < 0.16) lid = Math.sin((d / 0.16) * Math.PI); at += 2.6 + FW.random(i++, 11) * 2 }
      }
      for (const name in parts) {
        const item = parts[name]
        const [px, py] = item.pivot
        let rotate = keyValue(item.keys, "rotate", t, 0)
        let x = keyValue(item.keys, "x", t, 0), y = keyValue(item.keys, "y", t, 0)
        let sx = keyValue(item.keys, "scale", t, 1), sy = sx
        sx *= keyValue(item.keys, "scaleX", t, 1)
        sy *= keyValue(item.keys, "scaleY", t, 1)
        for (const sw of item.swings) if (t >= sw.from && t <= sw.to) {
          const fade = clamp((t - sw.from) / 0.2) * clamp((sw.to - t) / 0.2)
          const v = Math.sin((t - sw.from) * sw.speed * Math.PI * 2 + sw.phase) * sw.degrees * fade
          if (sw.prop === "rotate") rotate += v
          else if (sw.prop === "y") y += v
          else if (sw.prop === "x") x += v
          else if (sw.prop === "scale") { sx *= 1 + v / 100; sy *= 1 + v / 100 }
        }
        if (/^eye/i.test(name) && lid) sy *= 1 - lid * 0.92
        if (name === "mouth") {
          const shapes = item.el.querySelectorAll("[data-mouth]")
          if (shapes.length) {
            const want = open > 0.62 ? "wide" : open > 0.15 ? "open" : "closed"
            shapes.forEach((shape) => { shape.style.display = shape.getAttribute("data-mouth") === want || (want === "wide" && !item.el.querySelector('[data-mouth="wide"]') && shape.getAttribute("data-mouth") === "open") ? "" : "none" })
          } else sy *= 1 + open * 1.4
        }
        item.el.setAttribute("transform", (item.base ? item.base + " " : "") + "translate(" + (px + x).toFixed(2) + " " + (py + y).toFixed(2) + ") rotate(" + rotate.toFixed(2) + ") scale(" + sx.toFixed(4) + " " + sy.toFixed(4) + ") translate(" + -px + " " + -py + ")")
      }
    })
    return p
  }

  // ------------------------------------------------------------ loading
  const waits = []
  FW.wait = (promise) => { waits.push(Promise.resolve(promise)); return promise }
  FW.__ready = () => Promise.all(waits)

  // ------------------------------------------------------------ helpers for building scenes
  FW.el = function (tag, attrs = {}, parent) {
    const svgTags = ["svg", "g", "path", "circle", "ellipse", "rect", "line", "polygon", "polyline", "defs", "linearGradient", "radialGradient", "stop", "clipPath", "mask", "text", "use", "filter", "feGaussianBlur"]
    const el = svgTags.includes(tag) ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag)
    for (const key in attrs) {
      if (key === "text") el.textContent = attrs[key]
      else if (key === "html") el.innerHTML = attrs[key]
      else if (key === "style" && typeof attrs[key] === "object") Object.assign(el.style, attrs[key])
      else el.setAttribute(key, attrs[key])
    }
    if (parent) resolve(parent)[0].appendChild(el)
    return el
  }
})()
