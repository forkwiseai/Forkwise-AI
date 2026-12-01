"""The agent must know where things are in Forkwise and what is connected, so it never sends the user to a page that
does not exist and always offers a Connect button for what is missing."""
import asyncio
import json
import time

from app import db
from app.agent import appmap, tools


class FakeRun:
    wid = "w-test"
    user = {"id": "u-appmap"}


def link(provider, **meta):
    db.insert("connections", {"id": provider + "-1", "user_id": "u-appmap", "provider": provider, "account": "me", "meta": json.dumps(meta), "created_at": time.time()})


def test_map_lists_real_places_and_never_studio():
    text, links = appmap.answer("u-nobody", "all")
    assert "/app/settings/video" in text and "/app/plugins" in text and "/app/settings/connections" in text
    assert "no Studio page" in text
    assert any(item["label"].startswith("Hugging Face") for item in links)


def test_huggingface_is_a_plugin_not_an_account():
    text, links = appmap.answer("u-nobody", "huggingface")
    assert "/app/plugins" in text
    assert links[0]["path"] == "/app/plugins?open=hugging-face" and links[0]["connected"] is False


def test_connected_accounts_are_reported():
    link("github")
    link("google", services=["gmail", "calendar"])
    state = {item["key"]: item for item in appmap.live_state("u-appmap")}
    assert state["github"]["connected"] and state["google"]["connected"]
    assert "gmail" in state["google"]["note"]
    text, links = appmap.answer("u-appmap", "gmail")
    assert "connected." in text and links[0]["connected"] is True


def test_modal_is_optional_and_points_to_video_settings():
    text, links = appmap.answer("u-nobody", "modal")
    assert "/app/settings/video" in text
    assert "without it" in links[0]["note"]


def test_unknown_topic_is_not_guessed():
    text, links = appmap.answer("u-nobody", "zzz")
    assert "Unknown topic" in text and links == []


def test_tool_returns_connect_links_in_meta():
    out = asyncio.run(tools.forkwise_app(FakeRun(), {"what": "browser"}))
    assert out["ok"] and out["meta"]["connect"][0]["path"] == "/app/settings/browser"
