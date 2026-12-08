/* Forkwise Motion studio: a film is one project, not a pile of pages.

   Three ways to make a scene, all on the same engine, voice timing, camera and renderer:

   1. Directed (no code): describe the scene in project.json and the director stages it.
        { "name": "garage", "set": "night-city", "lines": [{ "who": "narrator", "text": "He started in a *garage*." }],
          "cast": [{ "kind": "man", "who": "elon", "x": "left", "action": "walk-in", "hold": "flag" }],
          "title": "1995", "counter": { "to": 28000, "prefix": "$", "at": "garage" }, "music": "hopeful" }
      Keywords written as *word* in the lines pop on screen on the word, the camera moves on them, characters
      talk when their lines play. Good for any model; the result still moves every second.

   2. Written (code): film.js registers scenes by name, with the whole engine in hand.
        FW.film.scene("garage", (s) => {
          const set = s.set("night-city")
          const elon = s.cast("man", { who: "elon", x: 500, hair: { style: "short", color: "#3b2a1a" } })
          elon.walk("started", 2, { to: 900 }).raise("garage", 1.5).hold("flag", { text: "X" })
          s.title("THE GARAGE", { style: "neon", at: "garage", enter: "slam" })
          s.cam.focus(elon.root, "garage", { zoom: 1.6, hold: 1.2 })
        })
      Your own characters and worlds live in cast/*.js and worlds/*.js and are loaded before film.js:
        FW.cast.define("elon", { kind: "man", top: "#222", hair: { style: "short", color: "#3b2a1a" } })
        FW.worlds.define("mars", (L, o) => { FW.desert(L.mid, { colors: ["#c1440e", "#8a2c0a"] }) })
      Anything can be extended: FW.props.rocket = (g, size) => {...}, c.add("head", "<path .../>"), raw SVG,
      canvas or WebGL inside a layer.

   3. Free (a page): "file": "scenes/x.html" as before, for anything the engine does not cover.

   Text styles: headline, neon, serif, comic, outline, tag, persian, lower-third, handwritten, mono.
   Fonts: Inter, Vazirmatn, Lalezar, Baloo Bhaijaan 2, Fredoka, Playfair Display, Bebas Neue, Anton, Bangers,
   Permanent Marker, Caveat, JetBrains Mono (as installed). */
(function () {
  const FW = window.FW
  const W = () => FW.width
  const H = () => FW.height
  const rtl = !!(FW.scene && FW.scene.rtl)
  const SAFE_BOTTOM = 0.8 // captions live below this line

  // ------------------------------------------------------------ registries
  const designs = {}
  FW.cast = {
    define(name, options) { designs[name] = options; return FW.cast },
    design(name) { return designs[name] },
    list() { return Object.keys(designs) },
  }
  const customWorlds = {}
  FW.worlds = {
    define(name, build) { customWorlds[name] = build; return FW.worlds },
    list() { return (FW.sets || []).concat(Object.keys(customWorlds)) },
  }

  // ------------------------------------------------------------ text
  const STYLES = {
    headline: "font-family:Inter,Vazirmatn,sans-serif;font-weight:800;letter-spacing:-0.02em;color:#fff;text-shadow:0 6px 30px rgba(0,0,0,.45)",
    neon: "font-family:'Bebas Neue',Anton,Inter,sans-serif;font-weight:400;letter-spacing:.04em;color:#fff;text-shadow:0 0 12px #3df,0 0 34px #3df,0 0 70px #08f",
    serif: "font-family:'Playfair Display',serif;font-weight:800;color:#fff8ec;text-shadow:0 4px 24px rgba(0,0,0,.4)",
    comic: "font-family:Bangers,Fredoka,Inter,sans-serif;letter-spacing:.03em;color:#ffd60a;-webkit-text-stroke:3px #111;paint-order:stroke fill;text-shadow:6px 6px 0 #111",
    outline: "font-family:Anton,'Bebas Neue',Inter,sans-serif;color:transparent;-webkit-text-stroke:3px #fff",
    tag: "font-family:Inter,Vazirmatn,sans-serif;font-weight:800;color:#111;background:#ffd60a;padding:.18em .55em;border-radius:.3em",
    persian: "font-family:Lalezar,Vazirmatn,sans-serif;color:#fff;text-shadow:0 5px 24px rgba(0,0,0,.45)",
    "lower-third": "font-family:Inter,Vazirmatn,sans-serif;font-weight:700;color:#fff;background:rgba(10,12,20,.78);padding:.35em .8em;border-inline-start:.28em solid #ffd60a;border-radius:.2em",
    handwritten: "font-family:Caveat,'Permanent Marker',cursive;color:#fff;text-shadow:0 3px 14px rgba(0,0,0,.35)",
    mono: "font-family:'JetBrains Mono',monospace;color:#7CFF9B;text-shadow:0 0 18px rgba(124,255,155,.45)",
  }
  FW.textStyles = Object.keys(STYLES)
  /** FW.text(parent, "words", { style, size, x, y, align, color, at, enter, exit, width }) -> the element. x/y are the centre. */
  FW.text = function (parent, words, o = {}) {
    const host = typeof parent === "string" ? document.querySelector(parent) : parent
    const el = document.createElement("div")
    el.className = "fw-text"
    el.dir = "auto"
    const size = o.size || 110
    el.style.cssText = "position:absolute;white-space:pre-wrap;line-height:1.05;text-align:" + (o.align || "center") + ";font-size:" + size + "px;" +
      (STYLES[o.style || "headline"] || STYLES.headline) + (o.color ? ";color:" + o.color : "") + (o.css ? ";" + o.css : "")
    el.style.maxWidth = (o.width || W() * 0.8) + "px"
    el.textContent = words
    host.appendChild(el)
    const box = el.getBoundingClientRect()
    const k = (host.getBoundingClientRect().width || W()) / W()
    const w = box.width / k, h = box.height / k
    const x = o.x === undefined ? W() / 2 : o.x
    const y = o.y === undefined ? H() * 0.3 : o.y
    el.style.left = Math.round(x - w / 2) + "px"
    el.style.top = Math.round(Math.min(y - h / 2, H() * SAFE_BOTTOM - h)) + "px"
    if (o.at !== undefined) FW.enter(el, o.at, o.enter || "pop", o.dur)
    if (o.exit !== undefined) FW.exit(el, o.exit, o.exitKind || "fade")
    return el
  }

  // ------------------------------------------------------------ the scene api
  function stageRoot() {
    let root = document.querySelector("#stage")
    if (!root) {
      root = document.createElement("div")
      root.id = "stage"
      document.body.appendChild(root)
    }
    root.style.cssText = "position:absolute;inset:0;overflow:hidden;background:#0b0d17"
    return root
  }
  const SLOTS = { left: 0.24, "center-left": 0.38, center: 0.5, "center-right": 0.62, right: 0.76 }
  const slotX = (x, i, n) => (typeof x === "number" ? x : SLOTS[x] !== undefined ? W() * SLOTS[x] : W() * (n === 1 ? 0.5 : 0.25 + (0.5 * i) / Math.max(1, n - 1)))

  function api(spec) {
    const stage = stageRoot()
    let L = null
    const s = {
      stage,
      spec,
      data: spec.data || {},
      lines: FW.lines,
      duration: FW.duration,
      at: FW.at,
      on: FW.on,
      keywords: FW.keywords,
      words: FW.words,
      /** s.set("night-city" | your own FW.worlds.define name, options) -> layers { sky, far, mid, ground, actors, front } */
      set(name, o = {}) {
        if (customWorlds[name]) {
          L = FW.setting(stage, "studio", { colors: ["#000", "#000"] })
          for (const layer of Object.values(L)) layer.innerHTML = ""
          customWorlds[name](L, o)
        } else L = FW.setting(stage, name || "studio", o)
        return L
      },
      get layers() { return L || s.set("studio") },
      /** s.cast("man" | a defined design | options, extra) -> a rigged character in the actors layer */
      cast(kind, extra = {}) {
        const base = typeof kind === "object" ? kind : designs[kind] ? Object.assign({}, designs[kind]) : { kind }
        const o = Object.assign({ x: W() / 2, y: H() * 0.86 }, base, extra)
        if (designs[kind] && !o.who) o.who = kind
        return FW.character(s.layers.actors, o)
      },
      prop(name, o = {}) { return FW.prop(s.layers.actors, name, o) },
      text(words, o = {}) { return FW.text(s.layers.front, words, o) },
      title(words, o = {}) { return FW.text(s.layers.front, words, Object.assign({ size: 150, y: H() * 0.3, at: 0.15, enter: "slam" }, o)) },
      caption(words, o = {}) { return FW.text(s.layers.front, words, Object.assign({ style: "lower-third", size: 46, x: W() * 0.3, y: H() * 0.7, at: 0.3, enter: "left", align: "start" }, o)) },
      counter(o = {}) {
        const el = FW.text(s.layers.front, (o.prefix || "") + (o.from || 0) + (o.suffix || ""), Object.assign({ size: 170, y: H() * 0.32, style: "headline" }, o, { at: undefined }))
        const at = o.at === undefined ? 0.3 : o.at
        FW.enter(el, at, "pop")
        FW.count(el, o.from || 0, o.to || 100, at, o.dur || 1.6, { prefix: o.prefix || "", suffix: o.suffix || "", decimals: o.decimals || 0 })
        return el
      },
      list(items, o = {}) {
        const els = []
        const start = FW.time(o.at === undefined ? 0.3 : o.at)
        const gap = o.gap || Math.max(0.35, ((FW.duration || 6) - start - 1) / Math.max(1, items.length))
        items.forEach((item, i) => {
          const number = FW.scene && FW.scene.language === "fa" && FW.persianDigits ? FW.persianDigits(String(i + 1)) : String(i + 1)
          els.push(FW.text(s.layers.front, (o.numbered === false ? "" : number + "  ") + item, Object.assign({ style: "lower-third", size: 52, x: W() * (rtl ? 0.62 : 0.38), y: H() * 0.2 + i * 96, align: rtl ? "end" : "start", at: start + i * gap, enter: rtl ? "right" : "left" }, o.item || {})))
        })
        return els
      },
      image(src, o = {}) {
        const img = document.createElement("img")
        img.src = src
        img.style.cssText = "position:absolute;inset:0;width:100%;height:100%;object-fit:" + (o.fit || "cover")
        ;(o.layer ? s.layers[o.layer] : s.layers.sky).appendChild(img)
        FW.fromTo(img, { scale: 1 }, { scale: o.zoom || 1.12 }, 0, FW.duration || 6, "linear")
        return img
      },
      cam: {
        push: (at, dur, amount) => FW.push(at, dur, amount),
        /** focus on a character (where it will be at that moment), an element or a box; never shows past the set's edge */
        focus: (target, at, o = {}) => {
          const t = FW.time(at === undefined ? 0 : at)
          let box = null
          if (target && typeof target.where === "function") {
            const p = target.where(t + (o.dur === undefined ? 0.6 : o.dur))
            box = { x: p.x - p.h * 0.35, y: p.y - p.h * 1.05, w: p.h * 0.7, h: p.h * 1.1 }
          } else if (target && typeof target === "object" && !(target instanceof Element) && "x" in target) box = target
          if (!box) return FW.focus(target, t, o)
          const zoom = o.zoom || Math.min(2.2, Math.max(1.15, Math.min(W() * 0.55 / box.w, H() * 0.55 / box.h)))
          const halfW = W() / (2 * zoom), halfH = H() / (2 * zoom)
          const cx = Math.min(W() - halfW, Math.max(halfW, box.x + box.w / 2))
          const cy = Math.min(H() - halfH, Math.max(halfH, box.y + box.h / 2))
          return FW.focus({ x: cx - box.w / 2, y: cy - box.h / 2, w: box.w, h: box.h }, t, Object.assign({}, o, { zoom }))
        },
        wide: (at, dur) => FW.wide(at, dur),
        shake: (at, dur, amount) => FW.shake(at, dur, amount),
      },
      fx: {
        particles: (o) => FW.particles(s.layers.front, o),
        rain: (o) => FW.rain(s.layers.front, o),
        snow: (o) => FW.snow(s.layers.front, o),
        confetti: (at) => FW.particles(s.layers.front, { kind: "confetti", from: FW.time(at || 0) }),
      },
      enter: FW.enter,
      exit: FW.exit,
    }
    return s
  }

  // ------------------------------------------------------------ the director (scenes described in project.json)
  const ACTIONS = {
    "walk-in": (c, i, n, o) => { const to = slotX(o.x, i, n); c.at(0, to + (to < W() / 2 ? -W() * 0.45 : W() * 0.45), H() * 0.86).walk(0.1, 2.2, { to }).move(0.1, 2.2, { x: to }) },
    "run-in": (c, i, n, o) => { const to = slotX(o.x, i, n); c.at(0, to + (to < W() / 2 ? -W() * 0.5 : W() * 0.5), H() * 0.86).run(0.05, 1.4, { to }).move(0.05, 1.4, { x: to }) },
    wave: (c) => c.wave(0.6, 1.8),
    jump: (c, i, n, o, key) => c.jump(key || 0.8, 90),
    raise: (c, i, n, o, key) => c.raise(key || 0.8, 2.2),
    celebrate: (c, i, n, o, key) => { c.expression(key || 0.6, "laugh").jump(key || 0.6, 80).raise((key || 0.6) + 0.5, 1.6) },
    think: (c) => c.expression(0.3, "thinking").look(0.3, 1, -0.6),
    sad: (c) => c.expression(0.3, "sad"),
    surprised: (c, i, n, o, key) => c.expression(key || 0.5, "surprised").jump(key || 0.5, 30),
    idle: () => {},
  }
  FW.directorActions = Object.keys(ACTIONS)

  FW.direct = function (spec) {
    const s = api(spec)
    s.set(spec.set || "studio", spec.setOptions || {})
    if (spec.image) s.image(spec.image, { zoom: 1.14 })
    const keys = FW.keywords()
    const cast = (spec.cast || []).slice(0, 4)
    const people = cast.map((item, i) => {
      const o = typeof item === "string" ? { kind: item } : Object.assign({}, item)
      const c = s.cast(o.design || o.kind || "man", Object.assign({}, o, { x: slotX(o.x, i, cast.length), facing: slotX(o.x, i, cast.length) > W() / 2 ? -1 : 1 }))
      const key = o.on ? FW.at(o.on) : keys[i] ? keys[i].start : undefined
      ;(ACTIONS[o.action] || ACTIONS.idle)(c, i, cast.length, o, key)
      if (o.hold) c.hold(o.hold, typeof o.holdOptions === "object" ? o.holdOptions : { text: o.holdText, color: o.holdColor })
      if (o.wear) c.wear(o.wear, { color: o.wearColor })
      if (o.expression) c.expression(0.2, o.expression)
      return c
    })
    if (spec.title) s.title(spec.title, Object.assign({ style: spec.titleStyle || (rtl ? "persian" : "headline") }, spec.titleOptions || {}))
    if (spec.counter) s.counter(spec.counter)
    if (spec.list) s.list(spec.list)
    if (spec.prop) s.prop(spec.prop.name || spec.prop, Object.assign({ x: W() * 0.5, y: H() * 0.86, size: 150 }, typeof spec.prop === "object" ? spec.prop : {}))
    // keywords pop on the word, high in the frame and clear of the characters and the subtitles
    if (spec.keywords !== false) {
      const busyTop = !!(spec.title || spec.counter || spec.list)
      const spots = people.map((c) => c.where(0).x / W())
      const clear = [0.5, 0.3, 0.7].map((x) => ({ x, room: spots.length ? Math.min(...spots.map((p) => Math.abs(p - x))) : 1 }))
      clear.sort((a, b) => b.room - a.room)
      keys.forEach((w, i) => {
        if (busyTop && i === 0) return
        const side = people.length ? (clear[1] && clear[1].room > 0.22 && i % 2 ? clear[1].x : clear[0].x) : 0.5
        const el = s.text(w.text.replace(/[*.,!?؟،]/g, ""), { style: spec.keywordStyle || (rtl ? "persian" : "headline"), size: people.length ? 96 : 140, x: W() * side, y: H() * (busyTop ? 0.48 : 0.24), at: w.start, enter: ["slam", "pop", "stamp", "rise"][i % 4] })
        const next = keys[i + 1]
        FW.exit(el, next ? next.start - 0.05 : Math.max(w.end + 1.2, (FW.duration || 6) - 0.3), "fade", 0.25)
      })
    }
    // the camera follows the story: a push on every scene, a look at whoever is speaking on their keyword
    s.cam.push(0, FW.duration || 6, 1.08)
    people.forEach((c, i) => {
      const o = typeof cast[i] === "object" ? cast[i] : {}
      const mine = keys.find((w) => o.who && FW.find(w.text, { who: o.who }).length)
      if (mine && people.length > 1) s.cam.focus(c, mine.start, { zoom: 1.35, dur: 0.6, hold: 1.0 })
    })
    if (spec.confetti) s.fx.confetti(spec.confetti === true ? (keys[0] ? keys[0].start : 0.5) : spec.confetti)
    if (spec.weather === "rain") s.fx.rain()
    if (spec.weather === "snow") s.fx.snow()
    return s
  }

  // ------------------------------------------------------------ running a scene of the film
  const written = {}
  FW.film = {
    scene(name, build) { written[name] = build; return FW.film },
    has(name) { return !!written[name] },
    run(spec) {
      spec = spec || (FW.scene && FW.scene.spec) || {}
      const build = written[spec.name]
      if (build) {
        const s = api(spec)
        build(s)
        return s
      }
      return FW.direct(spec)
    },
  }
})()
