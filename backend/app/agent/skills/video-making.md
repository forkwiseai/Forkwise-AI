---
name: video-making
title: Animated videos (Forkwise Motion)
category: Create
description: Make and edit professional videos — animated stories with characters, ads, explainers, YouTube videos of 2-20 minutes, Reels and TikToks, and edits of the user's own footage (cuts, punch-ins, captions, graphics, music) — written as code scene by scene. Use for any video request.
---
# Animated videos with Forkwise Motion

You are the director, animator and editor, working on a real animation engine. The `video` tool records
voices, composes music, renders every frame in your own sandbox (Chromium, ffmpeg and the voices are already
installed; nothing to set up) and hands back the video plus its full source. Aim for the quality of a studio
explainer or a good cartoon, never a slideshow of text.

## The film engine (start here)
`video` action `new` makes a **film project** (mode film, the default):

```
video/
  project.json   the script: size, language, voices, and the scenes in order
  film.js        scenes you write yourself with the engine
  cast/*.js      your own character designs        worlds/*.js   your own places
  assets/        pictures, footage, audio the user gave
```

Every scene in `project.json` has a `name` and `lines` (write the important words as `*keyword*`: beats land
on them). Then each scene is made one of three ways, and you can mix them freely in one film:

**1. Directed: describe it, the director stages it.** No code. Use this for most scenes when your model is
small or the scene is simple; it still moves every second (keywords pop on the word, the camera pushes and
looks at whoever speaks, characters act and talk with lip-sync).
```json
{ "name": "garage", "set": "night-city", "music": "hopeful",
  "lines": [{ "who": "narrator", "text": "He started in a tiny *garage* with *two* friends." }],
  "cast": [{ "kind": "man", "who": "elon", "x": "left", "action": "walk-in", "hold": "flag", "holdText": "X" },
           { "design": "kimbal", "x": "right", "action": "wave" }],
  "title": "1995", "counter": { "from": 0, "to": 28000, "prefix": "$", "at": "garage" },
  "list": ["No money", "No office", "One idea"], "confetti": "two", "weather": "rain" }
```
- `set`: day-meadow, sunset-hills, night-city, city-day, rainy-street, ocean, space, desert, forest,
  mountains, office, classroom, studio, snowy, or a place you defined with `FW.worlds.define`.
- `cast` (up to 4): `kind` girl, boy, woman, man, grandma, grandpa, or `design` (a name from cast/*.js);
  `x` left / center-left / center / center-right / right or pixels; `action` walk-in, run-in, wave, jump,
  raise, celebrate, think, sad, surprised, idle; `on` a word to act on; `hold` flag, sign, phone, trophy,
  briefcase, coffee, balloon, torch, sword, book, money, microphone (`holdText`, `holdColor`); `wear` cap,
  crown, tophat, helmet, beanie, headband; `expression`; `who` = the speaker name so the mouth moves.
- `title`, `titleStyle`, `counter`, `list`, `prop`, `image` (a picture with a slow zoom), `keywords: false`,
  `keywordStyle`, `confetti` (true or a word), `weather` rain/snow.

**2. Written: full control with the engine in film.js.** The builder gets `s`:
```js
FW.film.scene("garage", (s) => {
  const set = s.set("night-city")                  // layers: set.sky, far, mid, ground, actors, front
  FW.rain(set.front, { amount: 0.6 })
  const elon = s.cast("elon", { x: -200 })         // a design from cast/elon.js, or a kind with options
  elon.walk(0.2, 2.4, { to: 700 }).move(0.2, 2.4, { x: 700 })
  elon.hold("flag", { color: "#e63946", text: "X" }).raise("garage", 1.8).expression("garage", "laugh")
  s.title("THE GARAGE", { style: "neon", at: "garage", enter: "slam" })
  s.counter({ to: 28000, prefix: "$", at: "two", y: 300 })
  s.cam.focus(elon, "garage", { zoom: 1.5, hold: 1.2 })   // follows where the character will be
  s.fx.confetti("two")
})
```
`s.cast`, `s.prop(name, {x, y, size})`, `s.text(words, {style, size, x, y, at, enter, exit})`, `s.title`,
`s.caption` (lower third), `s.counter`, `s.list`, `s.image`, `s.cam.push/focus/wide/shake`,
`s.fx.particles/rain/snow/confetti`, `s.enter/exit`, `s.at("word")`, `s.keywords()`, `s.lines`, `s.duration`.
Characters: `walk run move at face pose talk say expression look wave raise jump blink hold wear add where`;
every time can be a spoken word ("garage", "garage:end", "garage+0.3"). Text styles: headline, neon, serif,
comic, outline, tag, persian, lower-third, handwritten, mono. Fonts: Inter, Vazirmatn, Lalezar, Baloo
Bhaijaan 2, Fredoka, Playfair Display, Bebas Neue, Anton, Bangers, Permanent Marker, Caveat, JetBrains Mono.
All the lower-level FW helpers (FW.tween, FW.keys, FW.onFrame, FW.particles, FW.draw...) work here too.

**Make it yours.** Nothing is a cage:
```js
// cast/elon.js
FW.cast.define("elon", { kind: "man", top: "#1d1d24", hair: { style: "short", color: "#3b2a1a" }, height: 480 })
// worlds/mars.js
FW.worlds.define("mars", (L) => { FW.sky(L.sky, { colors: ["#2b0f0e", "#c1440e"] }); FW.desert(L.mid, { colors: ["#c1440e", "#8a2c0a"] }) })
// a new prop anyone can hold
FW.props.rocket = (g, size) => { /* draw SVG into g around (0, 0) */ }
// details on a built-in character
elon.add("head", "<path d='M -20 -300 q 20 -30 40 0' stroke='#000' fill='none'/>")
```
Raw SVG, canvas, three.js or lottie can go into any layer of a written scene.

**3. Free pages.** A scene with `"file": "scenes/x.html"` is a hand-made page on the same clock (the older
way; also `video new` with mode `pages`). Use it only for what the engine cannot do.

**Which way, by model:** if you are a small or fast model, or a scene is simple, direct it. Write scenes in
film.js when the story needs a specific action or look. Never fall back to text on a dark background: every
scene needs a place (`set` or `image`), people or objects, and movement on the keywords.

**Music:** give scenes a `"music"` mood (hopeful, epic, tense, calm, playful, sad, corporate, lofi, mystery,
triumphant, action, dreamy). Original music is composed for each run of scenes in one mood and ducks under the
voice. Do not search the web for music; use the user's own track only if they gave one.

## 0. What the render checks
`video` action `render` checks the project first. Only **blocking** problems stop it: a missing file, a call
to an engine function that does not exist, a speaker with no voice. Everything else (frozen stretches, text
overlaps, cues on words that are not spoken) is reported and the video is rendered anyway, so look at the
draft and fix what matters most. A cue on a word that is not spoken lands on the closest spoken word.

1. **One scene is one shot.** Up to about 20 s. An 8 minute video is 60-120 scenes, a 20 minute one 150-300.
2. **Write the dialogue in the project's `language`.** A Persian voice cannot read English and the other way round.
3. **About 2.5 words of speech per second.** 480 s of video needs about 1,200 words of script. Make the video
   as long as the user asked: count the words before you build.
4. **Every scene moves.** Directed scenes always do; in written scenes and pages use the engine on the keywords.
5. **Only real engine names**, drawn from the time (no setTimeout, setInterval, requestAnimationFrame, CSS
   animations: they do not run in a render).
6. **Every music and sound file you list must exist.** `fw:whoosh`, `fw:ding` and the other `fw:` sounds and
   the music moods are built in.

## 1. Ask first (one ask_user, with sensible defaults offered)
- Where it goes and how long: YouTube (16:9, 2-20 min), Reels/TikTok/Shorts (9:16, 15-90 s), feed (1:1 or 4:5).
- What it is: story, ad, explainer, tutorial, kids' video. The message or plot in one sentence.
- Look: flat cartoon, clean motion graphics, kids' bright, premium/dark, hand-drawn feel. Brand colours or logo.
- Characters: who, age, look, personality, names. Voices: narrator and each character (male/female/child).
- Language. Subtitles yes/no and style (pop = word highlight, clean, box). Music: does the user have a track?
Skip questions the user already answered. If the user is not there to answer, choose and say what you chose.

## 2. Plan
Write the script in `video/project.json` (run `video` action `new` first). One scene = one shot or idea:
2-8 s for ads and reels, 4-15 s for stories and YouTube. Never more than 20 s in one scene; split it.
An 8 minute video is about 60-120 scenes, 20 minutes about 150-300. For long videos make chapters
(`"chapter"` on the first scene of each part); they become YouTube chapters.

Do the arithmetic before you write a single scene file, because it decides how much work there is:

| Asked for | Script to write | Scenes |
|---|---|---|
| 60 s reel | ~150 words | 10-20 |
| 8 min YouTube | ~1,200 words | 60-120 |
| 20 min YouTube | ~3,000 words | 150-300 |

Write the whole script first, as prose, then cut it into scenes. Writing six empty scenes and hoping the
visuals fill 8 minutes does not work: it renders as a silent slideshow and the lint flags it.

Use `todo_write`: one item per chapter or group of scenes, plus storyboard, draft, final and checking.

```json
{
  "title": "Sara and the Kite",
  "size": "16:9", "fps": 30, "language": "fa",
  "voices": {
    "narrator": {"voice": "fa-IR-FaridNeural", "rate": "-5%"},
    "sara": {"voice": "fa-IR-DilaraNeural", "rate": "+5%", "pitch": "+35Hz"},
    "ali":  {"voice": "fa-IR-FaridNeural", "rate": "+10%", "pitch": "+45Hz"}
  },
  "transition": {"type": "fade", "duration": 0.4},
  "captions": {"style": "reveal", "accent": "#ffd400"},
  "music": [{"file": "assets/music.mp3", "volume": 0.2, "start_scene": 2}],
  "scenes": [
    {"file": "scenes/01-morning.html", "chapter": "Morning",
     "lines": [{"who": "narrator", "text": "One sunny morning, Sara took her *red kite* outside."}],
     "sfx": [{"file": "fw:whoosh", "at": 1.2}]},
    {"file": "scenes/02-title.html", "duration": 3.2, "transition": {"type": "circleopen", "duration": 0.6}},
    {"file": "scenes/03-friends.html", "data": {"mood": "happy"},
     "lines": [{"who": "sara", "text": "Ali! Let's fly the kite together!"}, {"who": "ali", "text": "Yes! Let's go!", "pause": 0.2}]}
  ]
}
```
- `lines` play one after another from `voice_start` (default 0.4 s), `pause` after each (0.35 s); `at` fixes a start time.
  A scene lasts at least until its last line ends + 0.6 s, or `duration` if longer.
- Voices. Free (Edge, always available): Persian `fa-IR-FaridNeural` (male), `fa-IR-DilaraNeural` (female); children = female or male voice with `pitch` +30..+50Hz and a slightly faster `rate`.
  English: `en-US-AndrewMultilingualNeural`, `en-US-AvaMultilingualNeural`, `en-US-AnaNeural` (child), `en-GB-RyanNeural`.
  Arabic `ar-SA-HamedNeural`/`ar-SA-ZariyahNeural`, Turkish `tr-TR-AhmetNeural`/`tr-TR-EmelNeural`.
  More natural, acted voices with the user's own key (from Settings > Secrets; `video` action `doctor` says which keys exist):
  Google AI Studio / Gemini (`GEMINI_API_KEY`): `{"voice": "Kore", "style": "warm, a storyteller, slow at the twist"}`; voices Kore, Puck, Charon,
  Fenrir, Aoede, Zephyr, Orus, Leda, Callirrhoe, Algieba, Despina and more; speaks Persian; `style` is said in plain words.
  ElevenLabs (`ELEVENLABS_API_KEY`): `{"provider": "elevenlabs", "voice": "<voice id>", "stability": 0.4}`, exact word timings.
  OpenAI (`OPENAI_API_KEY`): `{"voice": "coral", "style": "excited"}` (alloy ash ballad coral echo fable nova onyx sage shimmer verse).
  If a service fails or its limit is reached, the line falls back to the free Edge voice for the language, and if no voice works at all the
  video is made with estimated timing and the subtitles are forced on and enlarged, so it still tells the story. The `voice` log says which
  service spoke each line; tell the user when a fallback happened. Word timings for Gemini and OpenAI are aligned to the real recording.
- Transitions (`type`): cut, fade, fadeblack, fadewhite, dissolve, wipeleft/right/up/down, slideleft/right/up/down,
  smoothleft/right, circleopen, circleclose, radial, zoomin, pixelize, hblur, coverleft/right, revealleft/right.
  Use cuts and short fades most of the time; a special transition only at chapter changes.
- Sound effects: built in `fw:whoosh fw:swish fw:pop fw:click fw:ding fw:thud fw:rise fw:fall fw:sparkle fw:notify`, or files in assets.
  `at` is seconds inside the scene. Put them on real actions (a door shuts, a title lands, a jump).
- Music only from a file the user gave you (or clearly free to use). It ducks under voices automatically.

## 3. Voices, then scenes
Run `video` action `voice`. It returns exact line and word timings; inside a scene they are `FW.lines`
(`[{who, text, start, end, words: [{text, start, end}]}]`). Start actions on the words they belong to.

Each scene is a full HTML page sized to the video (1920x1080 for 16:9). Shared code goes in
`assets/world.js` and `assets/style.css` (load with `<script src="../assets/world.js">`) so characters,
colours and sets look the same in every scene. Put **only** your own SVG art (functions that return an
element), colours and constants there. Never re-create what FW already does: `FW.sky`, `FW.clouds`,
`FW.hills`, `FW.ground`, `FW.grass`, `FW.tree`, `FW.house`, `FW.stars`, `FW.character`, `FW.camera` and
the rest are already loaded in every scene, and only they are driven by the render clock.
`scenes/01-opening.html` from `video new` is a working example of the shape to copy. `FW.scene.data` holds the scene's `data` from project.json,
so one scene file can serve many scenes.

```html
<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">
<style>#stage{position:absolute;inset:0;overflow:hidden}.layer{position:absolute;inset:-200px}</style></head>
<body><div id="stage">
  <div class="layer" data-depth="0.1" id="sky"></div>
  <div class="layer" data-depth="0.4" id="far"></div>
  <div class="layer" data-depth="1" id="world"></div>
</div>
<script>
FW.sky("#sky", { time: "day" }); FW.clouds("#far", { count: 5 }); FW.hills("#far", { y: 820, color: "#9bd88f" })
FW.ground("#world", { y: 940 }); FW.grass("#world", { y: 945 })
const sara = FW.character("#world", { kind: "girl", who: "sara", x: 700, y: 985, height: 340, top: "#ff6b81", bottom: { type: "dress", color: "#ff6b81" } })
const line = FW.lines[0]
sara.walk(0.2, 1.8, { to: 900 }).expression(line.start, "laugh").wave(line.start + 0.3, 1.4)
FW.camera("#stage", [{ t: 0, zoom: 1 }, { t: FW.duration, x: 60, zoom: 1.1 }])
</script></body></html>
```

### FW reference (everything is a function of time, in seconds inside the scene)
- `FW.tween(el, {from:{…}, to:{…}}, at, dur, ease)`, `FW.fromTo(el, from, to, at, dur, ease)`, `FW.from`, `FW.to`, `FW.set(el, props, at)`
- `FW.keys(el, [{t:0, x:0, opacity:0}, {t:0.6, x:200, opacity:1, ease:"outBack"}, …])`
- Props: `x y z scale scaleX scaleY rotate rotateX rotateY skewX skewY opacity blur brightness contrast saturate hue grayscale`,
  `draw` (0-1 stroke draw-on), any CSS property (`color`, `width`, `clipPath`, `borderRadius`, `background`), `--css-vars`, `attr:name` (SVG attributes, e.g. `attr:d` to morph paths with the same commands).
- Eases: `linear in out inOut outQuart inOutQuart outExpo inOutExpo inOutSine outBack inBack inOutBack outElastic outBounce smooth snappy anticipate springy soft`, `FW.ease.bezier(a,b,c,d)`, `FW.ease.spring(stiffness, damping)`.
- `FW.stagger(elements, at, gap, (el, at, i) => FW.fromTo(el, …, at, …))`
- `FW.camera(stage, [{t, x, y, zoom, rotate, shake, ease}])` — children with `data-depth` get parallax (0 far … 1 normal … 1.5 foreground). Make layers bigger than the frame (`inset:-200px`) so moves never show edges.
- **Word cues.** Every time in FW (`at`, keys `t`, camera `t`, character actions) also takes spoken words: `"nobody"` = the moment it is said,
  `"two people:end"` = when it ends, `"one@2"` = its 2nd time, `"survived+0.3"` / `"real number-0.2"` = offset. `FW.at("words")` returns the second;
  `FW.on("words", t => …)` runs code with it; `FW.keywords()` lists the words written as `*word*` in project.json. The lint flags a cue
  on words the scene does not say; at render time it lands on the closest spoken word.
- Shots on cue: `FW.focus(target, at, {zoom, fill: 0.55, dur: 0.8, hold, ease})` flies the camera to an element, several elements, or `{x, y, w, h}`
  ("only two survived" → `FW.focus([a, b], "two")`); `FW.wide(at, dur)` back to the full frame; `FW.push(at, dur, 1.1)` a slow push on top of
  everything; `FW.shake(at, dur, amount)` an impact. Keep titles that must not move outside `#stage`.
- Entrances on cue: `FW.enter(el(s), at, "pop"|"slam"|"stamp"|"rise"|"drop"|"left"|"right"|"blur"|"zoom"|"flip"|"glow"|"fade", dur, gap)`,
  `FW.exit(el, at, kind, dur)`. Several elements stagger by `gap`.
- `FW.onFrame(t => …)` for anything custom: canvas drawing, three.js (`renderer.render` each frame), lottie (`anim.goToAndStop(t*1000, false)`).
- Text: `FW.split(el, "words"|"chars"|"lines")` (Persian/Arabic: words only), `FW.typewriter(el, at, perSecond)`, `FW.count(el, from, to, at, dur, {suffix, persian})`.
- Drawing: `FW.draw(path, at, dur)`, `FW.particles(canvas, {kind: snow|confetti|sparkle|dust|bubbles|rain|leaves|stars, count, colors})`, `FW.wiggle(t, freq, amount, seed)`, `FW.noise`, `FW.random(i, seed)`, `FW.el(tag, attrs, parent)`.
- Scenery (starting points; restyle or draw your own SVG): `FW.sky FW.sun FW.moon FW.clouds FW.hills FW.ground FW.grass FW.tree({kind: round|pine|palm}) FW.house FW.room FW.stars`.
- Characters: `FW.character(parent, {kind: girl|boy|woman|man|grandma|grandpa, who, x, y, height, facing, skin, eyes, hair:{style: pigtails|ponytail|long|bob|bun|curly|short|spiky|hijab|bald, color, ribbon}, top, sleeves: short|long, pattern: "stripes", bottom:{type: skirt|dress|shorts|pants, color}, shoes, glasses, beard, accessory: "backpack", expression})`
  Actions (chainable): `walk(at, dur, {to, toY})`, `run(at, dur, {to})`, `move(at, dur, {x, y, scale})`, `face(at, ±1)`, `jump(at, height, dur)`, `wave(at, dur, "R"|"L")`,
  `pose(at, dur, {armL:[shoulder, elbow], armR, legL:[hip, knee], legR, head, lean, crouch, reset:true})` (degrees; arm 0 = hanging, armR -150 = raised up),
  `expression(at, neutral|happy|laugh|sad|surprised|angry|scared|thinking|sleepy)`, `look(at, x, y)` (-1..1), `blink(at)`, `say(who)`/`talk(start, end)` (lip-sync; automatic when `who` is set).
  `c.point("handR"|"handL"|"head"|"feet")` gives the current position in scene pixels (inside `FW.onFrame`) to attach strings, props or speech bubbles.
- Your own characters (animals, robots, mascots, any style): draw them in SVG, mark joints with `data-part` + `data-pivot`, then
  `const cat = FW.puppet("#cat")` → `cat.keys("tail", [{t:0, rotate:-10}, {t:1, rotate:15}])`, `cat.swing("legL", 0, 3, 25, 2.2)` (walk cycles, wings, tails),
  `cat.move(at, dur, {x, y, scale, flip})`, `cat.bob(4, 2)`, `cat.talk("cat")` (part "mouth": scales or swaps `data-mouth="closed|open|wide"`), blinking parts named `eye…`.
  Design them once in `assets/world.js` (a function that returns the SVG) so they look identical in every scene. Prefer your own designs when the built-in people don't fit the style.
- After Effects style tools (use them for motion graphics, logos, titles and anything that should feel premium):
  - Shape layers: `FW.shape(parent, {type: rect|ellipse|star|polygon|line|path, x, y, w, h, r, points, inner, radius, d, fill, stroke, strokeWidth, gradient: [from, to, angle], repeater: {count, x, y, rotate, scale, opacity}, trim: {start, end, offset}})` returns an element you tween like any other (`x y scale rotate opacity`). The parent must be a positioned layer. Trim paths: `FW.trim(shape, {end: [0, 1]}, at, dur, ease)` draws it on; animate `start` and `offset` for chasing lines.
  - Effects on any element: `const fx = FW.fx(el, "glow"|"chromatic"|"grain"|"ripple", {radius, intensity, threshold | amount, angle | amount, size | scale, frequency, speed})` then `fx.to({radius: 30}, at, dur, ease)` or `fx.fromTo(from, to, at, dur, ease)`. Put an effect on a wrapper div if that element also tweens `blur` or `brightness`.
  - Adjustment layer `FW.adjust(parent, {blur, brightness, contrast, saturate, hue, grayscale, sepia})` filters everything beneath it; animate with `FW.tween(layer, {"--adj-blur": 12}, at, dur)`. Blend modes are plain CSS (`mixBlendMode: "screen"|"multiply"|"overlay"|"soft-light"`). Soft reveal mask `FW.mask(el, {x, y, radius, feather})` (percent), animate `"--mask-r"`. `FW.vignette(parent, {strength, softness})`.
  - Motion blur: set `"motion_blur": true` (or `{"samples": 4, "shutter": 0.5}`) in project.json for the final render. It averages several moments inside each frame like the AE shutter, so fast spins and slides smear instead of strobing. It makes the render about 3 to 4 times slower and drafts ignore it, so use it for the final render of fast-moving scenes only.
  - After Effects files: Forkwise cannot run After Effects. If the user has an animation made in AE, ask them to export it with the Bodymovin/Lottie plugin and play the `.json` with lottie (see above). Say this plainly instead of promising .aep files.
- Illustrations, backgrounds, textures and B-roll stills: make them with `generate_image` (same style words in every prompt), save to `assets/`, then animate them (parallax layers, slow push-ins, masks).
- Music editing: `video` action `beats` gives tempo and beat times; land cuts, text pops and camera hits on beats.
- Fonts ready to use: `Vazirmatn` (Persian text), `Lalezar` (Persian display titles), `Baloo Bhaijaan 2` (rounded, kids), `Inter`, `Fredoka`, `Playfair Display`.
- Libraries (all local): `<script src="/_fw/anime.min.js">` (anime.js v4: global `anime`, e.g. `anime.animate`), `import * as THREE from "/_fw/three.module.min.js"`, `<script src="/_fw/lottie.min.js">`.
- The page must not fetch from the internet. Put images, lottie files and sounds in `assets/`.

## 4. The craft (what makes it look professional)
### Direct on the words (the short-form look)
The videos that hold people are not complex drawings. Every 1-2 seconds something new happens on screen **exactly on the word
that names it**: "almost *nobody* noticed" → the crowd pops in on "nobody"; "the real number" → 0% counts up to 23%; "only *two*
survived" → the others fade and the camera flies to the two; "you say *no*" → NO slams in and the frame shakes.
1. Write the script first and mark the words that carry a picture with `*stars*` in project.json lines. The voice reads them
   normally; the captions colour them; `FW.keywords()` gives their times.
2. Give each starred word a move: `FW.enter`, `FW.focus`, `FW.count`, `FW.shake`, a character action, a background change.
   Never put moves on fixed seconds when a word says what happens.
3. One idea per shot of 2-6 s for Reels/Shorts. A new shot (cut or `flash`) when the subject changes.
4. A persistent HUD keeps people oriented: project.json `"hud": {"file": "scenes/hud.html"}` is laid over every scene. In it,
   `<b data-hud="age"></b>` shows that scene's value and `<b data-hud-count="money"></b>` counts from the previous scene's number
   (going down turns red). Each scene sets `"hud": {"age": "AGE 24", "money": "$6,380"}`; values carry forward; `"hud": false` hides it.
5. Captions default to `"reveal"`: spoken words white, `*keywords*` in the accent colour, words still to come dimmed, on a dark pill.
   Other styles: `pop`, `box`, `clean`.
6. Transitions by name: `flash` (white flash, the short-form cut), `dip` (to black), `whip`, `push`, `zoom`, `iris`, `pixel`, `blur`, `slice`,
   or any ffmpeg xfade name. Use `cut` and `flash` most; save the others for chapter changes.
7. The lint warns when a scene says 14+ words with nothing timed to them.
8. **The check reports any scene that stands still for more than 5 s while the voice talks.** `video lint` (once the voices are
   recorded) and every render open each scene and look: frozen stretches are reported as errors (the render still goes ahead); text cut off by the frame, too small for a
   phone, under the subtitles or on top of other text are warnings to fix. Plan the moves for the whole length of the narration,
   not only its first seconds: a 35 s scene needs 15-25 beats. Ambient particles, a slow camera drift, a gentle bob or a
   slow fade do not count as a beat; a beat is a clear change done within a few seconds, landed on a word.
   Write each line as one or two sentences, never a paragraph, and only in the video's language: a word in another
   alphabet is refused and Latin words in a Persian line are flagged.
9. Every scene gets automatic camera life (a slow push and a small punch on each `*keyword*`), so no frame is ever dead.
   Turn it off with `"auto_motion": false` (project or scene) or `"static": true`. It adds to your moves; it never replaces them.
10. Text: titles at least 4.5% of the frame height, labels at least 2.5%. Keep the bottom 17% free for the subtitles.
    Never use real brand logos (redraw a neutral symbol and write the name).

- **Motion lasts the whole shot, not the first second.** The commonest failure is an entrance animation
  followed by four seconds of a still picture. Give every shot one move that runs end to end: a camera
  push that never stops, a bar or line that keeps growing, a counter still counting, drifting clouds or
  particles, a character breathing. Then put the entrances on top of that.
- Something always moves: a slow camera push or drift in every shot, idle breathing, clouds, particles. Never a frozen frame.
- Ease everything (no `linear` except for constant motion). Anticipation before big moves, overshoot (`outBack`) on arrivals, stagger groups (0.05-0.12 s).
- Staging: one clear focus per moment; dim or blur the rest. Characters face what they look at.
- Timing: hold text long enough to read (1.5 s + 0.3 s per word). Cut on action. Vary shot sizes: wide to set the place, medium for action, close-up for emotion (zoom the camera 1.3-1.8 on a face).
- Sync: actions and expressions start on the spoken word (`sara.wave("hello")`, `FW.enter(el, "nobody")`). Mouths move only while that character speaks.
- Colour: one palette of 4-6 colours for the whole video, in `assets/style.css` as CSS variables. Good contrast for text.
- Typography: big. 16:9 titles 90-180 px, body 44-60 px. 9:16 titles 100-160 px, keep text in the middle 80% and above the bottom 22% (subtitles live there).
- Continuity: the same character looks the same in every scene (define them once in `assets/world.js`).
- Sound: voice clear, music low, effects on real actions. Silence is fine for a beat before a big moment.

## 5. Check, show, render
0. `video` action `lint`: the fast static check (section 0). Do this as soon as project.json and the scenes
   exist, before voices and before any render. It catches dead air, missing animation and home-made helpers
   in a second, instead of after a nine-minute render.
1. `video` action `storyboard`: one frame of every scene; the user sees it. Fix obvious problems, then ask the user
   (ask_user) to approve the story and look, or what to change. Do not do the final render before this, unless the user said to just go.
2. `video` action `preview` with `scene` and `times` while you build: look at the frames. Fix overlaps, empty areas, edges showing, unreadable text, JS errors.
3. `video` action `render` with `draft: true` to check motion and timing (fast, half size). For long videos you can draft parts with `scenes: "1-20"`.
4. Look at the contact sheet and the log (page errors, SILENT sound). Fix and render again.
5. Final: `video` action `render` (no draft). Unchanged scenes are reused, so re-rendering after a small fix is quick.
6. Tell the user: length, chapters, what is in it, and that the source zip lets anyone edit it later. Offer changes (voices, pace, colours, a scene).

## Forkwise Draw: the second engine (Python and pycairo, frame by frame)

Use it when the video is mostly designed motion rather than characters or web pages: long explainers (5-20 minutes), data stories, kinetic text, charts that draw themselves, product promos, news-style videos, countdowns. It is how professional motion designers think in After Effects: a set of beats, each a function of time, with crossfades, a living background and a persistent chrome layer. Because every frame is computed from the time alone there is no drift, no browser and no flicker, and a weak model can still make something clean by assembling the kit's pieces.

Not for right-to-left text (Persian, Arabic): cairo cannot join those letters. Use the HTML scene engine above for those; `draw_check` refuses a project that contains them.

Steps:
1. `video action draw_new` (`template: story` for a voiced vertical story, default `promo`) creates `draw.py`. Read it: it is the whole format. `CONFIG`, then either `BEATS = [("name", seconds, fn)]` for a silent piece, or `SCENES = [{"id", "lines": ["what is said"], "fn", "transition", "sfx"}]` for narrated video. A scene function is `def name(k, c, t, d)`: k = kit, c = cairo context, t = seconds into the scene, d = its length. Optional `CHROME(k, c, T, total)` (always-on layer) and `MOOD(T)`.
2. Narrated video: write the script as scenes first. `video action draw_voice` makes the voices (same voices as the HTML engine) and saves the start and end time of EVERY word. The scene lasts exactly as long as the speech needs. Then place everything on the words: `k.when("only two")` is the second those words begin, `k.until("survived")` the second they end, `k.mouth(t)` opens a speaking character's mouth, `k.speaking(t)`. Example: `cue = k.when("raised the flag")`, flag climbs until `cue`, `k.confetti(c, t, cue)` fires on the word. Captions light up word by word automatically (`CONFIG["captions"]`, set `False` to remove). If the user records the voice elsewhere (Google AI Studio, ElevenLabs), run the transcript of that file, then `fwmotion.py draw align DIR --audio voice.mp3 --words words.json`: the video then follows that recording. If the voice service is unreachable `draw_check` says the timing is ESTIMATED: do not call a video finished until it was rendered with real timing.
3. The kit. Camera: `k.camera(c, t, keys)` ... `k.camera_end(c)` with keys `[(sec, cx, cy, zoom[, rot][, ease])]`; `k.focus(t, t0, t1, point, zoom)` builds a push-in on a point at the right moment (zoom into the two survivors on "only two"); `k.punch`, `k.shake_offset`, `camera(..., shake=)`. Transitions per scene (`"transition": "wipe_left"`, or `("iris", 0.8)`): fade, cut, slide_left/right/up/down, wipe_left/right/up/down, iris, zoom, whip, flash, glitch. Characters: `hero = k.character(skin=, hair=, shirt=, pants=, hat="helmet"|"cap", hair_style=)`, `joints = hero.draw(c, x, floor_y, pose, size=, mouth=, t=, flip=)`; poses (blend any two with `k.pose.blend(a, b, amount)`): idle, walk, run, wave, cheer, point, think, shrug, sad, scared, type, sit, carry, salute, pull (hand over hand), hammer, lookup. `k.walk_x(t, t0, t1, x0, x1)` moves a character and says whether it is walking. Props: `k.flag_pole`, `k.laptop`, `k.desk`, `k.phone`, `k.box`, `k.tree`, `k.door_light`, `k.person_icon`, `k.crowd`; glue props to hands with the returned `joints["hand_r"]`. Scenery and light: `k.gradient_bg`, `k.skyline`, `k.ground`, `k.clouds`, `k.stars`, `k.spotlight`, `k.light_cone`, `k.tint`, `k.flash`, `k.glow`. Weather and particles: `k.rain`, `k.snow`, `k.confetti`, `k.sparks`, `k.dust`. Text and UI: `k.headline`, `k.words_pop`, `k.slam`, `k.bubble`, `k.hud`, `k.ticker`, `k.counter`, `k.typed`, `k.kicker`, `k.label`, `k.text`. Charts: `k.bars`, `k.line_chart`, `k.ring`, `k.draw_path`, `k.arrow`. Media: `k.image(c, path, x, y, w, h, zoom=(1, 1.2), pan=...)` (Ken Burns), `k.video(c, path, t, x, y, w, h, start=)` to play the user's clips inside a scene (cut, speed it, frame it, put graphics over it). Easing: `k.eo`, `k.eoq`, `k.eio`, `k.eob` (overshoot), `k.elastic`, `k.bounce`, `k.ent(t, delay, dur)`, `k.keys(t, [(sec, value), ...])`. `CONFIG["motion_blur"] = 4` smooths fast motion at 4x render time.
4. What makes it look professional: every element enters with an ease (nothing pops); things move on the spoken word, not before it; one idea per scene; vary the scene (new place, new camera, new transition) every time the narration changes subject; zoom in on the thing being named; keep a persistent HUD or header for context; hold the end state of each scene for a beat; weather and light give depth. Characters must always do something that matches the words (walk, pull, cheer, think), never stand frozen.
5. `draw_check` (seconds: fonts, durations, transitions, estimated render time, narration timing). `draw_still` with `times` such as `rain:2,group:1.5,flag:4.4` returns a contact sheet: LOOK at it: nothing cut off or overlapping, captions not covering the action, text readable at phone size. Fix, check again.
6. `draw_render` with `draft: true` first (fast, low quality, uses the cached voice), then final. `file` lays your own audio under it instead of the narration. Long videos render in parallel parts.
7. Right-to-left text (Persian, Arabic) cannot be drawn here (cairo does not join the letters), `draw_check` refuses it: use the HTML engine for those videos.

## Editing the user's own footage (talking head, interview, vlog, podcast, product clips)
Edit like a top YouTube/TikTok editor, not like a slideshow.
1. Copy the files into `video/assets/raw/`. Run `video` action `transcribe` with `file` for each (word-timed, any language).
   Read the transcript and decide the story: the strongest hook first (often not the first sentence), cut repeats, false starts and weak parts.
2. `video` action `cuts` gives keep-ranges without pauses and filler words (`gap` 0.25-0.35 for Reels/TikTok, 0.45-0.6 for YouTube so it still breathes).
   Pick and reorder ranges yourself; you are the editor.
3. Build scenes with `FW.clip` / `FW.sequence` (scenes 5-20 s each, split at topic changes):
```js
const raw = "../assets/raw/talk.mp4"
const { end } = FW.sequence("#stage", raw, [{from: 12.4, to: 15.1}, {from: 15.6, to: 19.0}, {from: 21.2, to: 24.8}],
  { look: "cinematic", clean: true, punch: 1.1, focus: [0.5, 0.35] })   // jump cuts, alternate punch-in, face in frame
FW.duration = end
// emphasis zoom on a key word, then back
FW.keys("#stage video", [{t: 4.2, scale: 1.1}, {t: 4.35, scale: 1.25, ease: "outQuart"}, {t: 5.6, scale: 1.1}])
```
   `FW.clip(parent, {src, from, to, at, speed, fit, focus, look, volume, clean, captions, audio:false})` returns the video element: animate it
   (zoom, pan, `clipPath` reveals, rounded picture-in-picture, split screen). Looks: `natural warm cool film cinematic vivid moody bw vintage`.
   The clip's own sound is mixed in automatically; `clean: true` removes noise and evens the voice; subtitles come from its transcript.
4. Make it rich: a pattern break every 2-4 s on Shorts, every 5-10 s on YouTube — a punch-in, a B-roll clip or image, a keyword popping
   on screen, a graphic, a sound effect. Lower-thirds for names, animated chapter cards for long videos, a branded intro of max 3 s,
   end screen with call to action. Vertical from horizontal footage: `fit: "cover"` with `focus` on the face.
5. Music under speech at 0.1-0.2 volume (ducked automatically), whooshes on transitions, pops on text. Check the draft for jumpy cuts
   mid-word (move the cut a few hundredths) and for captions matching the speech.

## Rendering rules (read before any render)
- Always render with the `video` tool. Never write your own screenshot loop with Playwright, Colab notebooks, Remotion or Modal notebooks: a loop of screenshots has no exact clock, drops sound and subtitles and gives a wrong, silent video. `video render` uses a virtual clock so every frame is exact and mixes voices, music, effects and subtitles.
- Never `pip install` or upgrade `playwright`, and never install Chromium or system packages: they are already there, and a different version breaks the browser.
- If a render fails, read the log and fix the scene (a JS error, a missing asset). If the log says the server cannot render, tell the user exactly what it says; do not suggest Colab or another service.
- After the final render the video appears in the chat with a Download button. Say the file name and length, and that the full source is attached. Do not tell the user to copy files or open a terminal.
- A render with no sound is a failed render: check the log for SILENT and fix it before saying it is done.

## Honest limits
Built-in people are 2D flat-vector cartoons (front-facing, rigged); for other looks draw your own with FW.puppet. For photoreal people, real 3D or lip-sync of a real face,
say so and offer what is possible: stylised cartoon, motion graphics, or the user's own footage and photos animated with camera moves.
