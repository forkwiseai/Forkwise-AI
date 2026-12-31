"""Providers that deserialize tool JSON reject a function with no parameters field.
Stub tools have an empty property list, so cleaning used to drop parameters and the
sixth tool in a build run (research) came back as HTTP 422."""
from app.agent import llm, specs, toolcatalog


def test_every_cleaned_tool_keeps_parameters():
    sent, _, stubbed = toolcatalog.build(list(specs.BUILTIN), core=toolcatalog.CORE)
    cleaned = llm.clean_tools(sent)
    assert cleaned[5]["function"]["name"] == "research"
    assert "research" in stubbed
    for tool in cleaned:
        parameters = tool["function"].get("parameters")
        assert isinstance(parameters, dict), tool["function"]["name"]
        assert parameters.get("type") == "object"
        assert isinstance(parameters.get("properties"), dict)


def test_stub_tool_keeps_an_open_parameter_object():
    stub = toolcatalog.stub(specs.BUILTIN[5])
    cleaned = llm.clean_tools([stub])[0]["function"]["parameters"]
    assert cleaned["type"] == "object"
    assert cleaned["properties"] == {}
    assert cleaned.get("additionalProperties") is True


def test_missing_parameters_are_filled_in():
    cleaned = llm.clean_tools([{"type": "function", "function": {"name": "ping", "description": "Ping."}}])
    assert cleaned[0]["function"]["parameters"] == {"type": "object", "properties": {}}
