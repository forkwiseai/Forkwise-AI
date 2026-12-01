from app import plugins


def test_catalog_ids_are_unique_and_connectors_are_https():
    ids = [item["id"] for item in plugins.CATALOG]
    assert len(ids) == len(set(ids))
    for item in plugins.CATALOG:
        assert item["category"] in plugins.CATEGORIES, item["id"]
        for connector in item.get("connectors", []):
            assert connector["url"].startswith("https://"), item["id"]


def test_no_key_plugins_exist_and_brands_are_exposed():
    for plugin_id in ("deepwiki", "svelte-docs", "sequential-thinking", "accessibility", "hugging-face"):
        assert plugin_id in plugins.BY_ID
    assert plugins.public(plugins.BY_ID["github"])["brand"] == "github"
    assert plugins.public(plugins.BY_ID["hugging-face"])["brand"] == "huggingface"
    assert plugins.public(plugins.BY_ID["accessibility"])["brand"] == ""
