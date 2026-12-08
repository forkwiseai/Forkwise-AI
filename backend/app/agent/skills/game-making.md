---
name: game-making
title: Games (web, Godot, Unity)
category: Create
description: Design and build real, playable games: 2D and 3D web games that run in the preview, Godot 4 projects, and Unity C# for the user to open. Game design, architecture, juice, playtesting and publishing.
---
# Making games

A game is finished when someone can pick it up and play it for five minutes without help, and wants to play
again. Build for that, not for a list of features.

## 1. Choose the engine with the user
- **Web, 2D** (default for most requests): `scaffold` template `game-2d` (Phaser 3). Runs in the preview at
  once, on phones and desktops, publishes as static files (itch.io, Netlify, the user's own site).
- **Web, 3D**: `game-3d` (three.js). For 3D worlds, runners, simple shooters, showcases.
- **Godot 4**: `game-godot`. When the user wants a desktop or mobile game they keep developing in an editor,
  or asks for Godot. The project is imported headless here to catch errors; the user opens it in Godot.
- **Unity**: `game-unity`. Unity cannot run here: write the C# and a precise setup guide, push it to their
  GitHub repository, and say plainly that they open it in Unity. Unreal Engine: the same (C++ or Blueprint
  plans), and say that Forkwise cannot build or run it here.
Ask (one ask_user) only what changes the build: genre and the one thing the player does, art style, platform,
controls. If the user said "you decide", pick and say what you picked.

## 2. Design before code (write it to GAME.md)
- The core loop in one sentence (jump between platforms, collect, avoid; or aim, shoot, dodge). Everything else
  serves it.
- Win and lose conditions, the difficulty curve (first 30 seconds easy and teaching, then rising), the levels or
  the generator, the scoring, what keeps the player coming back (best score, unlocks, daily seed).
- Controls for keyboard, mouse and touch. Every game in Forkwise works on a phone.

## 3. Architecture that survives growth
- Scenes or states: Boot/Preload, Menu, Game, Pause, GameOver. Never one giant file.
- Tuning in one config object (speeds, gravity, spawn rates), levels as data (arrays or JSON), entities as
  small classes or components. A fixed timestep for physics when the game needs exact behaviour.
- Assets: sprites from generate_image (transparent PNG, consistent style; make a sprite sheet for animation),
  or draw them in code as the starters do. Music: `python3 /opt/forkwise/motion/fwmotion.py music <mood> <seconds>
  -o public/music.wav` composes an original loop (moods: action, playful, epic, tense, calm, lofi...). Sound
  effects: the starter's synth, or short generated sounds.

## 4. Juice (what makes a game feel good)
Screen shake on hits, particles on pickups, squash and stretch on jumps, easing on every UI move, hit pause of a
few frames, sounds on every action, a number that pops when score changes, a clear death and restart in under a
second. Add these once the loop works; they matter more than another feature.

## 5. Playtest like a player
- Start the dev server (the scaffold does), open the preview, take screenshots at desktop and phone width.
- Drive it with the browser tool: press keys, click, wait, screenshot. Read the console for errors after every
  run. A game with a console error is broken.
- Play the first minute yourself through the browser tool: can you lose? can you win? does restart work?
  is the difficulty fair? Fix what a player would hit first.
- `npm run build` must pass before you finish; open the built version too.

## 6. Ship it
Web games: `npm run build`, then put `dist/` online with the ship skill or zip it for itch.io (HTML5 game,
index.html at the root). Godot: explain the export presets. Push the source to GitHub when the user linked it.
