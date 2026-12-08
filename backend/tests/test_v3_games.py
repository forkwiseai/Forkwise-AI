"""Game starters: every template writes a complete project; web games declare how to install and run."""
import json

from app.agent import gamekit, scaffolds


def test_every_game_template_is_complete():
    for template in gamekit.TEMPLATES:
        assert template in scaffolds.TEMPLATES
        files, installs, services = scaffolds.files_for(template, "Star Hopper", "star-hopper")
        assert files and "README.md" in files and ".gitignore" in files
    files, installs, services = scaffolds.files_for("game-2d", "Star Hopper", "star-hopper")
    package = json.loads(files["package.json"])
    assert "phaser" in package["dependencies"] and services[0]["port"] == 5173
    for scene in ("Boot", "Menu", "Game", "GameOver"):
        assert "src/scenes/" + scene + ".js" in files
    assert "touch" in files["src/scenes/Game.js"]


def test_godot_scripts_use_tabs_and_unity_has_setup_steps():
    godot, _, _ = scaffolds.files_for("game-godot", "Star Hopper", "star-hopper")
    assert "\t" in godot["scripts/player.gd"] and "    velocity" not in godot["scripts/player.gd"]
    assert 'run/main_scene="res://scenes/main.tscn"' in godot["project.godot"]
    unity, installs, services = scaffolds.files_for("game-unity", "Star Hopper", "star-hopper")
    assert installs == [] and services == []
    assert "CharacterController" in unity["Assets/Scripts/PlayerController.cs"] and "Unity Hub" in unity["README.md"]
