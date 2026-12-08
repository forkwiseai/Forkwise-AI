"""Game starters for the scaffold tool: a playable game on the first run, built the way game teams build them.

- game-2d: Phaser 3 + Vite. Boot (textures drawn in code, no asset files needed), Menu, Game, GameOver scenes,
  arcade physics, keyboard and touch controls, juice (particles, camera shake, tweens), a tiny sound synth,
  a best score kept in the browser, a FIT scaler for every screen size.
- game-3d: three.js + Vite. A third-person runner on a lit, fogged level with shadows, a follow camera, collectibles,
  obstacles, a HUD and a win and lose loop, keyboard and touch.
- game-godot: a Godot 4 project (platformer: player, coins, a level, a HUD) the user opens in the editor; checked
  headless in the sandbox when Godot is installed.
- game-unity: C# scripts and a setup guide for a Unity 6 project (a third-person controller, a game manager,
  collectibles, a HUD). Unity itself cannot run in the sandbox, so the agent says so and pushes the files to the
  user's repository for them to open.
Every starter is a base to build the user's game on, not the game itself."""
import json

PHASER = "^3.88.2"
THREE = "^0.170.0"
VITE = "^5.4.11"


def readme(title, body):
    return "# " + title + "\n\n" + body.strip() + "\n"


def game_2d(name, title):
    package = {"name": name, "private": True, "version": "0.1.0", "type": "module",
               "scripts": {"dev": "vite --host 0.0.0.0 --port 5173", "build": "vite build", "preview": "vite preview --host 0.0.0.0 --port 4173"},
               "dependencies": {"phaser": PHASER}, "devDependencies": {"vite": VITE}}
    files = {
        "package.json": json.dumps(package, indent=2) + "\n",
        "vite.config.js": 'import { defineConfig } from "vite"\n\nexport default defineConfig({\n  base: "./",\n  server: { host: "0.0.0.0", port: 5173, allowedHosts: true },\n  build: { chunkSizeWarningLimit: 2000 }\n})\n',
        "index.html": """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no" />
    <title>""" + title + """</title>
    <style>html,body{margin:0;height:100%;background:#0e0f1a;overflow:hidden;touch-action:none}#game{width:100%;height:100%}</style>
  </head>
  <body>
    <div id="game"></div>
    <script type="module" src="/src/main.js"></script>
  </body>
</html>
""",
        "src/main.js": """import Phaser from "phaser"
import Boot from "./scenes/Boot.js"
import Menu from "./scenes/Menu.js"
import Game from "./scenes/Game.js"
import GameOver from "./scenes/GameOver.js"

// One place for sizes and tuning, so the game can be balanced without hunting through scenes.
export const CONFIG = { width: 1280, height: 720, gravity: 1400, speed: 360, jump: 680, lives: 3 }

new Phaser.Game({
  type: Phaser.AUTO,
  parent: "game",
  backgroundColor: "#0e0f1a",
  scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_BOTH, width: CONFIG.width, height: CONFIG.height },
  physics: { default: "arcade", arcade: { gravity: { y: CONFIG.gravity }, debug: false } },
  input: { activePointers: 3 },
  scene: [Boot, Menu, Game, GameOver],
})
""",
        "src/lib/sfx.js": """// A tiny synth: game sounds without sound files. sfx.play("jump" | "coin" | "hit" | "win")
let context = null
function ctx() {
  if (!context) context = new (window.AudioContext || window.webkitAudioContext)()
  return context
}
const SOUNDS = {
  jump: { type: "square", from: 300, to: 620, time: 0.14, gain: 0.08 },
  coin: { type: "triangle", from: 880, to: 1760, time: 0.12, gain: 0.1 },
  hit: { type: "sawtooth", from: 220, to: 60, time: 0.3, gain: 0.12 },
  win: { type: "triangle", from: 520, to: 1040, time: 0.5, gain: 0.1 },
}
export const sfx = {
  muted: false,
  play(name) {
    if (this.muted) return
    const s = SOUNDS[name]
    if (!s) return
    const c = ctx()
    const osc = c.createOscillator()
    const gain = c.createGain()
    osc.type = s.type
    osc.frequency.setValueAtTime(s.from, c.currentTime)
    osc.frequency.exponentialRampToValueAtTime(s.to, c.currentTime + s.time)
    gain.gain.setValueAtTime(s.gain, c.currentTime)
    gain.gain.exponentialRampToValueAtTime(0.0001, c.currentTime + s.time)
    osc.connect(gain).connect(c.destination)
    osc.start()
    osc.stop(c.currentTime + s.time + 0.02)
  },
}
""",
        "src/scenes/Boot.js": """import Phaser from "phaser"

// Draws every texture in code, so the game runs with no asset files. Replace these with real art
// (load.image / load.spritesheet in preload) when you have it; the keys stay the same.
export default class Boot extends Phaser.Scene {
  constructor() { super("Boot") }

  create() {
    const g = this.make.graphics({ x: 0, y: 0, add: false })
    g.fillStyle(0x6ee7b7).fillRoundedRect(0, 0, 48, 64, 12).fillStyle(0x0e0f1a).fillCircle(32, 20, 5)
    g.generateTexture("player", 48, 64).clear()
    g.fillStyle(0xfacc15).fillCircle(14, 14, 14).fillStyle(0xfde68a).fillCircle(10, 10, 5)
    g.generateTexture("coin", 28, 28).clear()
    g.fillStyle(0xf43f5e).fillTriangle(0, 40, 22, 0, 44, 40)
    g.generateTexture("spike", 44, 40).clear()
    g.fillStyle(0x334155).fillRect(0, 0, 200, 32).fillStyle(0x475569).fillRect(0, 0, 200, 6)
    g.generateTexture("ground", 200, 32).clear()
    g.fillStyle(0xffffff).fillCircle(4, 4, 4)
    g.generateTexture("spark", 8, 8).clear()
    for (let i = 0; i < 60; i++) g.fillStyle(0xffffff, Math.random() * 0.6 + 0.2).fillCircle(Math.random() * 1280, Math.random() * 720, Math.random() * 2)
    g.generateTexture("stars", 1280, 720).destroy()
    this.scene.start("Menu")
  }
}
""",
        "src/scenes/Menu.js": """import Phaser from "phaser"

export default class Menu extends Phaser.Scene {
  constructor() { super("Menu") }

  create() {
    const { width, height } = this.scale
    this.add.image(width / 2, height / 2, "stars")
    const title = this.add.text(width / 2, height * 0.36, \"""" + title.replace('"', "'") + """\", { fontFamily: "Inter, Arial", fontSize: "84px", fontStyle: "900", color: "#ffffff" }).setOrigin(0.5)
    this.tweens.add({ targets: title, y: title.y - 12, duration: 1400, yoyo: true, repeat: -1, ease: "Sine.inOut" })
    const best = Number(localStorage.getItem("best") || 0)
    this.add.text(width / 2, height * 0.52, "Best: " + best, { fontFamily: "Inter, Arial", fontSize: "28px", color: "#94a3b8" }).setOrigin(0.5)
    const start = this.add.text(width / 2, height * 0.68, "Press SPACE or tap to play", { fontFamily: "Inter, Arial", fontSize: "32px", color: "#6ee7b7" }).setOrigin(0.5)
    this.tweens.add({ targets: start, alpha: 0.3, duration: 700, yoyo: true, repeat: -1 })
    const go = () => this.scene.start("Game")
    this.input.keyboard.once("keydown-SPACE", go)
    this.input.once("pointerdown", go)
  }
}
""",
        "src/scenes/Game.js": """import Phaser from "phaser"
import { CONFIG } from "../main.js"
import { sfx } from "../lib/sfx.js"

export default class Game extends Phaser.Scene {
  constructor() { super("Game") }

  create() {
    const { width, height } = this.scale
    this.score = 0
    this.lives = CONFIG.lives
    this.worldWidth = width * 4
    this.add.tileSprite(0, 0, this.worldWidth, height, "stars").setOrigin(0).setScrollFactor(0.2)
    this.physics.world.setBounds(0, 0, this.worldWidth, height + 200)

    // level: ground with gaps, floating platforms, coins and spikes
    this.platforms = this.physics.add.staticGroup()
    for (let x = 0; x < this.worldWidth; x += 200) {
      if (x > 600 && Phaser.Math.Between(0, 9) === 0) continue
      this.platforms.create(x + 100, height - 16, "ground")
    }
    for (let i = 0; i < 18; i++) this.platforms.create(500 + i * 280, Phaser.Math.Between(height * 0.45, height * 0.72), "ground").setScale(0.6, 1).refreshBody()
    this.coins = this.physics.add.group({ allowGravity: false })
    for (let i = 0; i < 40; i++) {
      const coin = this.coins.create(300 + i * 120, Phaser.Math.Between(height * 0.3, height * 0.75), "coin")
      this.tweens.add({ targets: coin, y: coin.y - 10, duration: 600 + i * 7, yoyo: true, repeat: -1, ease: "Sine.inOut" })
    }
    this.spikes = this.physics.add.staticGroup()
    for (let i = 0; i < 14; i++) this.spikes.create(900 + i * 360, height - 52, "spike")

    this.player = this.physics.add.sprite(120, height - 120, "player").setCollideWorldBounds(true)
    this.player.body.setSize(40, 60)
    this.physics.add.collider(this.player, this.platforms)
    this.physics.add.overlap(this.player, this.coins, (player, coin) => this.collect(coin))
    this.physics.add.overlap(this.player, this.spikes, () => this.hurt())

    this.cameras.main.setBounds(0, 0, this.worldWidth, height).startFollow(this.player, true, 0.12, 0.12).setDeadzone(200, 120)
    this.sparks = this.add.particles(0, 0, "spark", { speed: { min: 80, max: 240 }, lifespan: 500, scale: { start: 1, end: 0 }, quantity: 12, emitting: false })

    this.hud = this.add.text(24, 20, "", { fontFamily: "Inter, Arial", fontSize: "28px", color: "#ffffff" }).setScrollFactor(0).setDepth(10)
    this.updateHud()

    this.keys = this.input.keyboard.addKeys("LEFT,RIGHT,UP,SPACE,A,D,W")
    this.touch = { left: false, right: false, jump: false }
    this.addTouchControls()
  }

  addTouchControls() {
    const { width, height } = this.scale
    const button = (x, label, key) => {
      const b = this.add.circle(x, height - 90, 56, 0xffffff, 0.12).setScrollFactor(0).setDepth(20).setInteractive()
      this.add.text(x, height - 90, label, { fontSize: "40px", color: "#ffffff" }).setOrigin(0.5).setScrollFactor(0).setDepth(21)
      b.on("pointerdown", () => (this.touch[key] = true))
      b.on("pointerup", () => (this.touch[key] = false))
      b.on("pointerout", () => (this.touch[key] = false))
    }
    if (this.sys.game.device.input.touch) {
      button(110, "◀", "left")
      button(250, "▶", "right")
      button(width - 120, "▲", "jump")
    }
  }

  collect(coin) {
    this.sparks.explode(12, coin.x, coin.y)
    coin.destroy()
    this.score += 10
    sfx.play("coin")
    this.updateHud()
    if (this.coins.countActive() === 0) this.finish(true)
  }

  hurt() {
    if (this.invincible) return
    this.lives -= 1
    sfx.play("hit")
    this.cameras.main.shake(250, 0.012)
    this.updateHud()
    if (this.lives <= 0) return this.finish(false)
    this.invincible = true
    this.player.setVelocityY(-CONFIG.jump * 0.7)
    this.tweens.add({ targets: this.player, alpha: 0.2, duration: 120, yoyo: true, repeat: 5, onComplete: () => { this.invincible = false; this.player.alpha = 1 } })
  }

  finish(won) {
    const best = Math.max(this.score, Number(localStorage.getItem("best") || 0))
    localStorage.setItem("best", String(best))
    if (won) sfx.play("win")
    this.scene.start("GameOver", { score: this.score, won })
  }

  updateHud() {
    this.hud.setText("Score " + this.score + "    " + "♥".repeat(Math.max(0, this.lives)))
  }

  update() {
    const k = this.keys
    const left = k.LEFT.isDown || k.A.isDown || this.touch.left
    const right = k.RIGHT.isDown || k.D.isDown || this.touch.right
    const jump = Phaser.Input.Keyboard.JustDown(k.UP) || Phaser.Input.Keyboard.JustDown(k.SPACE) || Phaser.Input.Keyboard.JustDown(k.W) || this.touch.jump
    const body = this.player.body
    this.player.setVelocityX(left ? -CONFIG.speed : right ? CONFIG.speed : body.velocity.x * 0.8)
    if (left || right) this.player.setFlipX(left)
    if (jump && body.blocked.down) {
      this.player.setVelocityY(-CONFIG.jump)
      this.touch.jump = false
      sfx.play("jump")
      this.tweens.add({ targets: this.player, scaleY: 1.18, scaleX: 0.86, duration: 90, yoyo: true })
    }
    if (this.player.y > this.scale.height + 60) {
      this.hurt()
      this.player.setPosition(Math.max(120, this.player.x - 300), 100).setVelocity(0, 0)
    }
  }
}
""",
        "src/scenes/GameOver.js": """import Phaser from "phaser"

export default class GameOver extends Phaser.Scene {
  constructor() { super("GameOver") }

  create(data) {
    const { width, height } = this.scale
    this.add.image(width / 2, height / 2, "stars")
    this.add.text(width / 2, height * 0.38, data.won ? "You win!" : "Game over", { fontFamily: "Inter, Arial", fontSize: "80px", fontStyle: "900", color: data.won ? "#6ee7b7" : "#f43f5e" }).setOrigin(0.5)
    this.add.text(width / 2, height * 0.52, "Score: " + data.score + "   Best: " + localStorage.getItem("best"), { fontFamily: "Inter, Arial", fontSize: "32px", color: "#e2e8f0" }).setOrigin(0.5)
    this.add.text(width / 2, height * 0.66, "SPACE or tap to play again", { fontFamily: "Inter, Arial", fontSize: "28px", color: "#94a3b8" }).setOrigin(0.5)
    const again = () => this.scene.start("Game")
    this.input.keyboard.once("keydown-SPACE", again)
    this.input.once("pointerdown", again)
  }
}
""",
        "README.md": readme(title, """
A 2D game made with Phaser 3 and Vite.

- Run: `npm install` then `npm run dev` (port 5173). Build for the web: `npm run build` (static files in `dist/`, ready for itch.io, Netlify or any host).
- Controls: arrows or A/D to move, Up, W or Space to jump; on phones, the on-screen buttons.
- Structure: `src/main.js` (config and tuning in CONFIG), `src/scenes/` (Boot draws the textures, Menu, Game, GameOver), `src/lib/sfx.js` (sounds made in code).
- Real art: load images or sprite sheets in a Preload scene with the same keys (player, coin, spike, ground) and the game keeps working.
"""),
        ".gitignore": "node_modules/\ndist/\n",
    }
    return files


def game_3d(name, title):
    package = {"name": name, "private": True, "version": "0.1.0", "type": "module",
               "scripts": {"dev": "vite --host 0.0.0.0 --port 5173", "build": "vite build", "preview": "vite preview --host 0.0.0.0 --port 4173"},
               "dependencies": {"three": THREE}, "devDependencies": {"vite": VITE}}
    return {
        "package.json": json.dumps(package, indent=2) + "\n",
        "vite.config.js": 'import { defineConfig } from "vite"\n\nexport default defineConfig({\n  base: "./",\n  server: { host: "0.0.0.0", port: 5173, allowedHosts: true }\n})\n',
        "index.html": """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no" />
    <title>""" + title + """</title>
    <link rel="stylesheet" href="/src/style.css" />
  </head>
  <body>
    <canvas id="scene"></canvas>
    <div id="hud"><span id="score">0</span><span id="message">Collect every orb. WASD or arrows to move, Space to jump.</span></div>
    <div id="touch"><button data-k="left">◀</button><button data-k="up">▲</button><button data-k="right">▶</button><button data-k="jump">⤒</button></div>
    <script type="module" src="/src/main.js"></script>
  </body>
</html>
""",
        "src/style.css": """html,body{margin:0;height:100%;overflow:hidden;background:#0b1020;font-family:Inter,system-ui,sans-serif;touch-action:none}
#scene{position:fixed;inset:0;width:100%;height:100%;display:block}
#hud{position:fixed;left:20px;top:16px;display:flex;gap:18px;align-items:center;color:#fff;text-shadow:0 2px 8px #0008;pointer-events:none}
#score{font-size:34px;font-weight:800}
#message{font-size:16px;opacity:.85}
#touch{position:fixed;right:16px;bottom:16px;display:none;gap:10px}
#touch button{width:64px;height:64px;border-radius:50%;border:0;background:#ffffff26;color:#fff;font-size:26px}
@media (pointer: coarse){#touch{display:flex}}
""",
        "src/main.js": """import * as THREE from "three"
import { Input } from "./input.js"
import { buildLevel } from "./level.js"

// The loop: read input, move the player with simple physics, collide with the level, update the camera.
const canvas = document.getElementById("scene")
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true })
renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
renderer.shadowMap.enabled = true
renderer.shadowMap.type = THREE.PCFSoftShadowMap
const scene = new THREE.Scene()
scene.background = new THREE.Color(0x0b1020)
scene.fog = new THREE.Fog(0x0b1020, 30, 110)
const camera = new THREE.PerspectiveCamera(60, 1, 0.1, 300)

scene.add(new THREE.HemisphereLight(0xbfd4ff, 0x20243a, 0.9))
const sun = new THREE.DirectionalLight(0xffffff, 1.6)
sun.position.set(20, 40, 10)
sun.castShadow = true
sun.shadow.mapSize.set(2048, 2048)
Object.assign(sun.shadow.camera, { left: -60, right: 60, top: 60, bottom: -60 })
scene.add(sun)

const level = buildLevel(scene)
const player = new THREE.Mesh(new THREE.CapsuleGeometry(0.6, 1.0, 6, 12), new THREE.MeshStandardMaterial({ color: 0x6ee7b7, roughness: 0.4 }))
player.castShadow = true
scene.add(player)
const state = { pos: new THREE.Vector3(0, 2, 0), vel: new THREE.Vector3(), onGround: false, score: 0, done: false }
const input = new Input()
const scoreEl = document.getElementById("score")
const messageEl = document.getElementById("message")

function resize() {
  renderer.setSize(innerWidth, innerHeight, false)
  camera.aspect = innerWidth / innerHeight
  camera.updateProjectionMatrix()
}
addEventListener("resize", resize)
resize()

const clock = new THREE.Clock()
const forward = new THREE.Vector3()
function step(dt) {
  const speed = 9, gravity = 26, jump = 10
  const turn = (input.right ? 1 : 0) - (input.left ? 1 : 0)
  const move = (input.up ? 1 : 0) - (input.down ? 1 : 0)
  state.vel.x = THREE.MathUtils.damp(state.vel.x, turn * speed, 10, dt)
  state.vel.z = THREE.MathUtils.damp(state.vel.z, -move * speed, 10, dt)
  if (input.jump && state.onGround) { state.vel.y = jump; state.onGround = false }
  state.vel.y -= gravity * dt
  state.pos.addScaledVector(state.vel, dt)
  state.onGround = false
  for (const box of level.solids) {
    const top = box.max.y
    if (state.pos.x > box.min.x - 0.5 && state.pos.x < box.max.x + 0.5 && state.pos.z > box.min.z - 0.5 && state.pos.z < box.max.z + 0.5 && state.pos.y - 1.1 < top && state.pos.y - 1.1 > top - 1.2 && state.vel.y <= 0) {
      state.pos.y = top + 1.1
      state.vel.y = 0
      state.onGround = true
    }
  }
  if (state.pos.y < -20) { state.pos.set(0, 4, 0); state.vel.set(0, 0, 0); messageEl.textContent = "You fell. Try again." }
  player.position.copy(state.pos)
  if (Math.abs(state.vel.x) + Math.abs(state.vel.z) > 0.5) player.rotation.y = Math.atan2(state.vel.x, state.vel.z)
  for (const orb of level.orbs) {
    if (!orb.visible) continue
    orb.rotation.y += dt * 2
    if (orb.position.distanceTo(state.pos) < 1.4) {
      orb.visible = false
      state.score += 1
      scoreEl.textContent = state.score + " / " + level.orbs.length
      if (state.score === level.orbs.length && !state.done) { state.done = true; messageEl.textContent = "You collected every orb!" }
    }
  }
  forward.set(state.pos.x, state.pos.y + 5, state.pos.z + 10)
  camera.position.lerp(forward, 1 - Math.exp(-6 * dt))
  camera.lookAt(state.pos.x, state.pos.y + 1, state.pos.z)
}

renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), 1 / 30)
  step(dt)
  renderer.render(scene, camera)
})
scoreEl.textContent = "0 / " + level.orbs.length
""",
        "src/level.js": """import * as THREE from "three"

// A level is data: platforms (x, y, z, width, depth) and orbs. Change the lists to design new levels.
const PLATFORMS = [[0, 0, 0, 14, 14], [0, 1.5, -16, 8, 8], [10, 3, -26, 8, 6], [0, 4.5, -36, 6, 6], [-10, 6, -46, 8, 8], [0, 7.5, -58, 14, 10]]
const ORBS = [[0, 2, -4], [0, 3.5, -16], [10, 5, -26], [0, 6.5, -36], [-10, 8, -46], [3, 9.5, -58], [-3, 9.5, -60]]

export function buildLevel(scene) {
  const solids = []
  const ground = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.9 })
  const edge = new THREE.LineBasicMaterial({ color: 0x818cf8 })
  for (const [x, y, z, w, d] of PLATFORMS) {
    const box = new THREE.BoxGeometry(w, 1, d)
    const mesh = new THREE.Mesh(box, ground)
    mesh.position.set(x, y - 0.5, z)
    mesh.receiveShadow = true
    mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(box), edge))
    scene.add(mesh)
    solids.push(new THREE.Box3().setFromObject(mesh))
  }
  const orbs = ORBS.map(([x, y, z]) => {
    const orb = new THREE.Mesh(new THREE.IcosahedronGeometry(0.5, 1), new THREE.MeshStandardMaterial({ color: 0xfacc15, emissive: 0xb45309, flatShading: true }))
    orb.position.set(x, y, z)
    orb.castShadow = true
    scene.add(orb)
    return orb
  })
  return { solids, orbs }
}
""",
        "src/input.js": """// Keyboard and touch in one place: read input.left, input.right, input.up, input.down, input.jump.
export class Input {
  constructor() {
    this.keys = new Set()
    addEventListener("keydown", (e) => this.keys.add(e.code))
    addEventListener("keyup", (e) => this.keys.delete(e.code))
    this.touch = {}
    for (const button of document.querySelectorAll("#touch button")) {
      const key = button.dataset.k
      button.addEventListener("pointerdown", () => (this.touch[key] = true))
      for (const ev of ["pointerup", "pointerleave", "pointercancel"]) button.addEventListener(ev, () => (this.touch[key] = false))
    }
  }
  has(...codes) { return codes.some((c) => this.keys.has(c)) }
  get left() { return this.has("ArrowLeft", "KeyA") || !!this.touch.left }
  get right() { return this.has("ArrowRight", "KeyD") || !!this.touch.right }
  get up() { return this.has("ArrowUp", "KeyW") || !!this.touch.up }
  get down() { return this.has("ArrowDown", "KeyS") }
  get jump() { return this.has("Space") || !!this.touch.jump }
}
""",
        "README.md": readme(title, """
A 3D game made with three.js and Vite.

- Run: `npm install` then `npm run dev` (port 5173). Build: `npm run build` (static files in `dist/`).
- Controls: WASD or arrows to move, Space to jump; on phones, the on-screen buttons.
- Structure: `src/main.js` (renderer, lights, the game loop and physics), `src/level.js` (the level as data), `src/input.js` (keyboard and touch).
- Models: load glTF files with three's GLTFLoader and replace the capsule and orbs; keep the loop as it is.
"""),
        ".gitignore": "node_modules/\ndist/\n",
    }


def game_godot(name, title):
    return {
        "project.godot": """; Engine configuration file.
config_version=5

[application]
config/name=\"""" + title + """\"
run/main_scene="res://scenes/main.tscn"
config/features=PackedStringArray("4.3")

[display]
window/size/viewport_width=1280
window/size/viewport_height=720
window/stretch/mode="canvas_items"

[input]
move_left={"deadzone": 0.5, "events": [Object(InputEventKey,"resource_local_to_scene":false,"resource_name":"","device":-1,"window_id":0,"alt_pressed":false,"shift_pressed":false,"ctrl_pressed":false,"meta_pressed":false,"pressed":false,"keycode":0,"physical_keycode":65,"key_label":0,"unicode":97,"location":0,"echo":false,"script":null)]}
move_right={"deadzone": 0.5, "events": [Object(InputEventKey,"resource_local_to_scene":false,"resource_name":"","device":-1,"window_id":0,"alt_pressed":false,"shift_pressed":false,"ctrl_pressed":false,"meta_pressed":false,"pressed":false,"keycode":0,"physical_keycode":68,"key_label":0,"unicode":100,"location":0,"echo":false,"script":null)]}
jump={"deadzone": 0.5, "events": [Object(InputEventKey,"resource_local_to_scene":false,"resource_name":"","device":-1,"window_id":0,"alt_pressed":false,"shift_pressed":false,"ctrl_pressed":false,"meta_pressed":false,"pressed":false,"keycode":0,"physical_keycode":32,"key_label":0,"unicode":32,"location":0,"echo":false,"script":null)]}
""",
        "scripts/player.gd": """extends CharacterBody2D

## Tuning lives here so the game can be balanced from the inspector.
@export var speed := 320.0
@export var jump_velocity := -620.0
@export var gravity := 1500.0

signal collected(total: int)
var coins := 0

func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity.y += gravity * delta
	if Input.is_action_just_pressed("jump") and is_on_floor():
		velocity.y = jump_velocity
	var direction := Input.get_axis("move_left", "move_right")
	velocity.x = direction * speed if direction else move_toward(velocity.x, 0, speed * 0.2)
	move_and_slide()
	if position.y > 1200:
		position = Vector2(100, 200)
		velocity = Vector2.ZERO

func collect() -> void:
	coins += 1
	collected.emit(coins)
""",
        "scripts/coin.gd": """extends Area2D

func _ready() -> void:
	body_entered.connect(_on_body_entered)

func _process(delta: float) -> void:
	rotation += delta * 2.0

func _on_body_entered(body: Node) -> void:
	if body.has_method("collect"):
		body.collect()
		queue_free()
""",
        "scripts/main.gd": """extends Node2D

@onready var label: Label = $HUD/Score

func _ready() -> void:
	$Player.collected.connect(func(total): label.text = "Coins: %d" % total)
""",
        "scenes/main.tscn": """[gd_scene load_steps=6 format=3]

[ext_resource type="Script" path="res://scripts/main.gd" id="1"]
[ext_resource type="Script" path="res://scripts/player.gd" id="2"]
[ext_resource type="Script" path="res://scripts/coin.gd" id="3"]

[sub_resource type="RectangleShape2D" id="body"]
size = Vector2(40, 60)

[sub_resource type="RectangleShape2D" id="floor"]
size = Vector2(2400, 40)

[node name="Main" type="Node2D"]
script = ExtResource("1")

[node name="Floor" type="StaticBody2D" parent="."]
position = Vector2(1200, 680)

[node name="Shape" type="CollisionShape2D" parent="Floor"]
shape = SubResource("floor")

[node name="Look" type="ColorRect" parent="Floor"]
offset_left = -1200.0
offset_top = -20.0
offset_right = 1200.0
offset_bottom = 20.0
color = Color(0.2, 0.25, 0.33, 1)

[node name="Player" type="CharacterBody2D" parent="."]
position = Vector2(120, 560)
script = ExtResource("2")

[node name="Shape" type="CollisionShape2D" parent="Player"]
shape = SubResource("body")

[node name="Look" type="ColorRect" parent="Player"]
offset_left = -20.0
offset_top = -30.0
offset_right = 20.0
offset_bottom = 30.0
color = Color(0.43, 0.9, 0.72, 1)

[node name="Camera" type="Camera2D" parent="Player"]

[node name="Coin" type="Area2D" parent="."]
position = Vector2(480, 600)
script = ExtResource("3")

[node name="Shape" type="CollisionShape2D" parent="Coin"]
shape = SubResource("body")

[node name="Look" type="ColorRect" parent="Coin"]
offset_left = -12.0
offset_top = -12.0
offset_right = 12.0
offset_bottom = 12.0
color = Color(0.98, 0.8, 0.08, 1)

[node name="HUD" type="CanvasLayer" parent="."]

[node name="Score" type="Label" parent="HUD"]
offset_left = 24.0
offset_top = 16.0
text = "Coins: 0"
""",
        "README.md": readme(title, """
A Godot 4 project (2D platformer starter).

- Open: install Godot 4.3 or newer, choose Import, and pick this folder's `project.godot`. Press F5 to play.
- Controls: A and D to move, Space to jump.
- Structure: `scenes/main.tscn` (the level, the player, a coin, the HUD), `scripts/player.gd` (movement, tuned with exported values), `scripts/coin.gd`, `scripts/main.gd`.
- Export: Project > Export, add Web, Windows, macOS, Linux or Android presets (the export templates install from the editor).
"""),
        ".gitignore": ".godot/\n*.import\nexport/\n",
    }


def game_unity(name, title):
    return {
        "Assets/Scripts/PlayerController.cs": """using UnityEngine;

/// Third-person movement with a CharacterController: walk, run, jump, gravity, camera-relative direction.
[RequireComponent(typeof(CharacterController))]
public class PlayerController : MonoBehaviour
{
    public float walkSpeed = 5f;
    public float runSpeed = 9f;
    public float jumpHeight = 1.6f;
    public float gravity = -20f;
    public Transform cameraTransform;

    CharacterController controller;
    Vector3 velocity;

    void Awake() { controller = GetComponent<CharacterController>(); }

    void Update()
    {
        var input = new Vector3(Input.GetAxisRaw("Horizontal"), 0f, Input.GetAxisRaw("Vertical")).normalized;
        var forward = cameraTransform ? Vector3.ProjectOnPlane(cameraTransform.forward, Vector3.up).normalized : Vector3.forward;
        var right = Vector3.Cross(Vector3.up, forward);
        var move = forward * input.z + right * input.x;
        var speed = Input.GetKey(KeyCode.LeftShift) ? runSpeed : walkSpeed;
        controller.Move(move * speed * Time.deltaTime);
        if (move.sqrMagnitude > 0.01f) transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(move), 12f * Time.deltaTime);
        if (controller.isGrounded && velocity.y < 0) velocity.y = -2f;
        if (controller.isGrounded && Input.GetButtonDown("Jump")) velocity.y = Mathf.Sqrt(jumpHeight * -2f * gravity);
        velocity.y += gravity * Time.deltaTime;
        controller.Move(velocity * Time.deltaTime);
    }
}
""",
        "Assets/Scripts/FollowCamera.cs": """using UnityEngine;

/// A smooth third-person camera that follows a target from behind and above.
public class FollowCamera : MonoBehaviour
{
    public Transform target;
    public Vector3 offset = new Vector3(0f, 4f, -8f);
    public float smooth = 8f;

    void LateUpdate()
    {
        if (!target) return;
        var wanted = target.position + offset;
        transform.position = Vector3.Lerp(transform.position, wanted, 1f - Mathf.Exp(-smooth * Time.deltaTime));
        transform.LookAt(target.position + Vector3.up * 1.2f);
    }
}
""",
        "Assets/Scripts/Collectible.cs": """using UnityEngine;

/// Spins, and tells the GameManager when the player touches it. Needs a trigger collider.
public class Collectible : MonoBehaviour
{
    public int value = 1;

    void Update() { transform.Rotate(0f, 90f * Time.deltaTime, 0f); }

    void OnTriggerEnter(Collider other)
    {
        if (!other.CompareTag("Player")) return;
        GameManager.Instance.Add(value);
        Destroy(gameObject);
    }
}
""",
        "Assets/Scripts/GameManager.cs": """using UnityEngine;
using UnityEngine.SceneManagement;

/// Score, win and restart in one place. Put it on an empty object in the scene.
public class GameManager : MonoBehaviour
{
    public static GameManager Instance { get; private set; }
    public int score;
    int total;

    void Awake() { Instance = this; total = FindObjectsByType<Collectible>(FindObjectsSortMode.None).Length; }

    public void Add(int value)
    {
        score += value;
        if (score >= total) Debug.Log("You win!");
    }

    void OnGUI()
    {
        GUI.Label(new Rect(20, 20, 300, 40), "Score: " + score + " / " + total, new GUIStyle { fontSize = 28, normal = { textColor = Color.white } });
    }

    void Update() { if (Input.GetKeyDown(KeyCode.R)) SceneManager.LoadScene(SceneManager.GetActiveScene().buildIndex); }
}
""",
        "README.md": readme(title, """
C# scripts for a Unity 6 game (third-person collectathon starter). Unity does not run in Forkwise's sandbox, so open it on your computer:

1. Create a new 3D (URP) project in Unity Hub, then copy this `Assets/Scripts` folder into its `Assets`.
2. Player: a Capsule with a CharacterController, tag `Player`, add `PlayerController` and drag the Main Camera into Camera Transform.
3. Camera: add `FollowCamera` to the Main Camera and set its Target to the player.
4. Collectibles: spheres with a trigger collider and `Collectible`. Add an empty object with `GameManager`.
5. Press Play. WASD to move, Shift to run, Space to jump, R to restart.
"""),
        ".gitignore": "[Ll]ibrary/\n[Tt]emp/\n[Oo]bj/\n[Bb]uild/\n[Bb]uilds/\n[Ll]ogs/\n[Uu]ser[Ss]ettings/\n*.csproj\n*.sln\n",
    }


TEMPLATES = {
    "game-2d": "2D game: Phaser 3 + Vite (scenes, physics, keyboard and touch, sounds, best score), playable at once",
    "game-3d": "3D game: three.js + Vite (lights, shadows, follow camera, level as data, collectibles, touch)",
    "game-godot": "Godot 4 project (2D platformer) for the user to open in the Godot editor",
    "game-unity": "Unity 6 C# scripts and setup guide (third-person controller, camera, collectibles, game manager)",
}


def files_for(template, title, name):
    if template == "game-2d":
        return game_2d(name, title), [("npm install --no-audit --no-fund", ".")], [{"name": "game", "command": "npm run dev", "cwd": ".", "port": 5173}]
    if template == "game-3d":
        return game_3d(name, title), [("npm install --no-audit --no-fund", ".")], [{"name": "game", "command": "npm run dev", "cwd": ".", "port": 5173}]
    if template == "game-godot":
        return game_godot(name, title), [("command -v godot >/dev/null && godot --headless --path . --import --quit 2>&1 | tail -20 || echo 'Godot is not installed here: open the project in the Godot editor.'", ".")], []
    if template == "game-unity":
        return game_unity(name, title), [], []
    return None, [], []
