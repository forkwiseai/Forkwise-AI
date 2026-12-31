import asyncio
import json
import re
import time
import httpx
from app import config

from app.agent import availability

RETRY_STATUS = [408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529]


class ModelError(Exception):
    pass


def with_cache(messages, model):
    if "claude" not in model["id"].lower() and "anthropic" not in model["id"].lower():
        return messages
    # Anthropic's own OpenAI-compatible endpoint does not support prompt caching; send it plain text only.
    if "api.anthropic.com" in str(model.get("url") or ""):
        return messages
    result = []
    for message in messages:
        if message["role"] == "system" and isinstance(message.get("content"), str):
            result.append({"role": "system", "content": [{"type": "text", "text": message["content"], "cache_control": {"type": "ephemeral"}}]})
        else:
            result.append(message)
    # Second breakpoint at the newest user or assistant text, so the history before it is read from cache on the next
    # step (5% of the input price on the 5.5 models) instead of paid in full every step: about 4.4x cheaper per task
    # (bench/economics.py). Tool messages are skipped because not every gateway accepts content blocks there.
    for index in range(len(result) - 1, 0, -1):
        message = result[index]
        if message.get("role") not in ("user", "assistant"):
            continue
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            result[index] = dict(message, content=[{"type": "text", "text": content, "cache_control": {"type": "ephemeral"}}])
            break
        if isinstance(content, list):
            texts = [part for part in content if isinstance(part, dict) and part.get("type") == "text" and part.get("text")]
            if texts:
                parts = [dict(part) for part in content]
                last = max(i for i, part in enumerate(parts) if part.get("type") == "text" and part.get("text"))
                parts[last]["cache_control"] = {"type": "ephemeral"}
                result[index] = dict(message, content=parts)
                break
    return result


def flat_text(content):
    if isinstance(content, str):
        return content
    if content is None:
        return ""
    pieces = []
    if isinstance(content, list):
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                pieces.append(part.get("text") or "")
            elif isinstance(part, str):
                pieces.append(part)
    return "\n".join(pieces)


def for_plain_models(messages, model):
    if not model["id"].startswith("@cf/"):
        return messages
    result = []
    for message in messages:
        copy = dict(message)
        if isinstance(copy.get("content"), list) or copy.get("content") is None:
            copy["content"] = flat_text(copy.get("content"))
        result.append(copy)
    return result


def headers_for(model):
    return {
        "Authorization": "Bearer " + model["api_key"],
        "Content-Type": "application/json",
        "HTTP-Referer": config.SITE_URL,
        "X-Title": "Forkwise",
    }


IMAGE_URL_PREFIX = re.compile(r"^data:image/(png|jpeg|jpg|webp|gif);base64,", re.IGNORECASE)


def fixed_call(call):
    function = dict(call.get("function") or {})
    arguments = function.get("arguments", "")
    if not isinstance(arguments, str):
        arguments = json.dumps(arguments if arguments is not None else {})
    try:
        parsed = json.loads(arguments) if arguments.strip() else None
    except ValueError:
        parsed = None
    if not isinstance(parsed, dict):
        arguments = "{}"
    function["arguments"] = arguments
    result = dict(call)
    result["type"] = "function"
    result["function"] = function
    return result


BAD_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]")


def scrub(text):
    if BAD_CHARS.search(text) is None:
        return text, False
    return BAD_CHARS.sub("", text), True


def tail_messages(messages, keep):
    head = []
    rest = messages
    if len(messages) > 0 and messages[0].get("role") == "system":
        head = messages[:1]
        rest = messages[1:]
    if len(rest) <= keep:
        return None
    cut = rest[len(rest) - keep:]
    while len(cut) > 0 and cut[0].get("role") != "user":
        cut = cut[1:]
    if len(cut) == 0:
        return None
    return head + cut


def drop_noise(text):
    if not isinstance(text, str) or len(text) < 400:
        return text
    sample = text[:2000]
    counts = {}
    for character in sample:
        counts[character] = counts.get(character, 0) + 1
    if max(counts.values()) >= 0.8 * len(sample):
        return "[a broken reply of " + str(len(text)) + " repeated characters was removed]"
    return text


def clean_messages(messages):
    result = []
    dirty = 0
    for message in messages:
        copy = dict(message)
        if copy.get("role") == "assistant" and copy.get("tool_calls"):
            copy["tool_calls"] = [fixed_call(call) for call in copy["tool_calls"] if isinstance(call, dict)]
        if copy.get("role") == "assistant":
            copy["content"] = drop_noise(copy.get("content"))
        content = copy.get("content")
        if isinstance(content, list):
            parts = []
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "text" and (part.get("text") or "").strip():
                    parts.append(part)
                elif part.get("type") == "image_url" and IMAGE_URL_PREFIX.match(str((part.get("image_url") or {}).get("url") or "")):
                    parts.append(part)
            content = parts if parts else None
        elif isinstance(content, str):
            if content.strip() == "":
                content = None
            else:
                content, changed = scrub(content)
                if changed:
                    dirty = dirty + 1
        copy["content"] = content
        if copy.get("role") == "assistant" and not copy.get("tool_calls") and content is None:
            continue
        if copy.get("role") == "user" and content is None:
            copy["content"] = "(empty message)"
        if copy.get("role") == "tool" and content is None:
            copy["content"] = "(no output)"
        result.append(copy)
    if dirty > 0:
        print("MODEL scrubbed bad characters from", dirty, "message(s)", flush=True)
    return result


def text_only(messages):
    result = []
    for message in messages:
        copy = dict(message)
        if isinstance(copy.get("content"), list):
            copy["content"] = flat_text(copy["content"]) or "(empty message)"
        result.append(copy)
    return clean_messages(result)


NAME_OK = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
PROPERTY_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
SCHEMA_TYPES = ["string", "number", "integer", "boolean", "array", "object"]


def clean_schema(value, depth=0):
    if not isinstance(value, dict) or depth > 6:
        return None
    kind = value.get("type")
    if isinstance(kind, list):
        picked = None
        for item in kind:
            if item in SCHEMA_TYPES:
                picked = item
                break
        kind = picked
    if kind not in SCHEMA_TYPES:
        kind = "object" if isinstance(value.get("properties"), dict) else "string"
    node = {"type": kind}
    if isinstance(value.get("description"), str) and value["description"].strip():
        node["description"] = value["description"][:1000]
    if isinstance(value.get("enum"), list):
        allowed = []
        for item in value["enum"]:
            if isinstance(item, (str, int, float, bool)):
                allowed.append(str(item))
        if len(allowed) > 0:
            node["type"] = "string"
            node["enum"] = allowed
            return node
    if kind == "array":
        node["items"] = clean_schema(value.get("items"), depth + 1) or {"type": "string"}
    if kind == "object":
        properties = {}
        source = value.get("properties")
        if isinstance(source, dict):
            for key in source:
                child = clean_schema(source[key], depth + 1)
                if child is None:
                    continue
                if not PROPERTY_OK.match(str(key)):
                    print("MODEL SCHEMA dropped bad property name:", str(key)[:60], flush=True)
                    continue
                properties[str(key)] = child
        if len(properties) == 0:
            hint = node.get("description", "")
            node = {"type": "string"}
            node["description"] = (hint + " Give it as a JSON object in a string.").strip()
            return node
        node["properties"] = properties
        required = []
        if isinstance(value.get("required"), list):
            for name in value["required"]:
                if isinstance(name, str) and name in properties:
                    required.append(name)
        if len(required) > 0:
            node["required"] = required
    return node


def tool_parameters(raw):
    """Every tool must carry a parameters object. Stub tools have an empty property list, and some
    providers reject the whole request with HTTP 422 when that field is missing."""
    schema = clean_schema(raw)
    if not isinstance(schema, dict) or schema.get("type") != "object" or not isinstance(schema.get("properties"), dict):
        schema = {"type": "object", "properties": {}}
    if isinstance(raw, dict) and raw.get("additionalProperties") is True:
        schema["additionalProperties"] = True
    return schema


def clean_tools(tools):
    if not tools:
        return tools
    result = []
    for tool in tools:
        if not isinstance(tool, dict):
            continue
        function = tool.get("function")
        if not isinstance(function, dict):
            continue
        name = str(function.get("name") or "")
        if not NAME_OK.match(name):
            print("MODEL TOOL SKIPPED, bad name:", name[:80], flush=True)
            continue
        cleaned = {"name": name}
        if isinstance(function.get("description"), str) and function["description"].strip():
            cleaned["description"] = function["description"][:4000]
        cleaned["parameters"] = tool_parameters(function.get("parameters"))
        result.append({"type": "function", "function": cleaned})
    return result


def tool_names(tools):
    found = []
    for tool in tools or []:
        function = tool.get("function") or {}
        found.append(str(function.get("name") or "?"))
    return found


def message_shapes(messages):
    parts = []
    for message in messages or []:
        content = message.get("content")
        if isinstance(content, list):
            kinds = []
            for part in content:
                kinds.append(str((part or {}).get("type"))[:5] if isinstance(part, dict) else "?")
            shape = "[" + "+".join(kinds) + "]"
        elif content is None:
            shape = "none"
        else:
            shape = str(len(str(content)))
        if message.get("tool_calls"):
            shape = shape + "+calls" + str(len(message["tool_calls"]))
        if message.get("tool_call_id"):
            shape = shape + "+id"
        parts.append(str(message.get("role")) + ":" + shape)
    return " ".join(parts)


def body_summary(body):
    parts = []
    for key in sorted(body.keys()):
        if key == "messages":
            parts.append("messages=" + str(len(body[key])))
        elif key == "tools":
            parts.append("tools=" + str(len(body[key])))
        else:
            parts.append(key + "=" + json.dumps(body[key])[:140])
    return " ".join(parts)


def merge_turns(messages):
    result = []
    for message in messages:
        last = result[-1] if len(result) > 0 else None
        same = last is not None and last.get("role") == message.get("role")
        plain = message.get("role") in ["user", "assistant"] and not message.get("tool_calls")
        if same and plain and not last.get("tool_calls"):
            left = last.get("content")
            right = message.get("content")
            if isinstance(left, str) and isinstance(right, str):
                joined = dict(last)
                joined["content"] = left + "\n\n" + right
                result[-1] = joined
                continue
        result.append(message)
    return result


def next_degrade(body, state):
    while state["step"] < 9:
        step = state["step"]
        state["step"] = step + 1
        if step == 0 and ("reasoning" in body or "reasoning_effort" in body):
            body.pop("reasoning", None)
            body.pop("reasoning_effort", None)
            return "without reasoning"
        if step == 1 and "stream_options" in body:
            del body["stream_options"]
            return "without stream_options"
        if step == 2:
            merged = merge_turns(body["messages"])
            if len(merged) != len(body["messages"]):
                body["messages"] = merged
                return "with same-role turns merged"
        if step == 3:
            plain = merge_turns(text_only(body["messages"]))
            if plain != body["messages"]:
                body["messages"] = plain
                return "with plain text messages"
        if step == 4 and "temperature" in body:
            del body["temperature"]
            return "without temperature"
        if step == 5 and "tool_choice" in body:
            del body["tool_choice"]
            return "without tool_choice"
        if step == 6 and body.get("max_tokens", 0) > 8192:
            body["max_tokens"] = 8192
            return "with max_tokens 8192"
        if step == 7 and body.get("tools"):
            kept = []
            for tool in body["tools"]:
                name = (tool.get("function") or {}).get("name") or ""
                if not name.startswith("my_") and not name.startswith("mcp__"):
                    kept.append(tool)
            if len(kept) != len(body["tools"]):
                body["tools"] = kept
                return "without custom and MCP tools"
        if step == 8 and body.get("tools"):
            del body["tools"]
            body.pop("tool_choice", None)
            return "without any tools"
    return None


def start_points(messages):
    found = []
    for index in range(len(messages)):
        message = messages[index]
        if message.get("role") == "user":
            found.append(index)
        elif message.get("role") == "assistant" and not message.get("tool_calls"):
            found.append(index)
    return found


def describe(message):
    content = message.get("content")
    if isinstance(content, list):
        shown = "(" + str(len(content)) + " parts)"
    elif content is None:
        shown = "(none)"
    else:
        shown = str(content)[:160].replace("\n", " ")
    calls = ""
    if message.get("tool_calls"):
        names = []
        for call in message["tool_calls"]:
            names.append(str((call.get("function") or {}).get("name")))
        calls = " calls=" + ",".join(names)
    return str(message.get("role")) + " len=" + str(len(str(content or ""))) + calls + " :: " + shown


# Narrows a rejected request down to the message that the provider will not take.
async def find_bad_message(model, body, stop_flag):
    messages = body["messages"]
    head = messages[:1] if len(messages) > 0 and messages[0].get("role") == "system" else []
    points = start_points(messages)
    if len(points) < 2:
        return None

    async def fails(start):
        trial = dict(body)
        trial["messages"] = head + messages[start:]
        trial["max_tokens"] = 16
        trial.pop("tools", None)
        trial.pop("tool_choice", None)
        trial.pop("stream_options", None)
        try:
            await stream_once(model, trial, None, {"any": False}, stop_flag)
            return False
        except ModelError as problem:
            return str(problem).startswith("HTTP 400")
        except Exception:
            return False

    low = 0
    high = len(points) - 1
    if not await fails(points[low]):
        return None
    if await fails(points[high]):
        print("MODEL BISECT even the last turn alone is refused; the system prompt or the provider is at fault", flush=True)
        return None
    while high - low > 1:
        middle = (low + high) // 2
        if await fails(points[middle]):
            low = middle
        else:
            high = middle
    print("MODEL BISECT the provider refuses the history from message", points[low], "of", len(messages), flush=True)
    for index in range(points[low], min(points[high] + 1, len(messages))):
        print("MODEL BISECT  [" + str(index) + "]", describe(messages[index]), flush=True)
    worked = estimate_tokens(head + messages[points[high]:])
    refused = estimate_tokens(head + messages[points[low]:])
    print("MODEL BISECT accepted about", worked, "tokens, refused about", refused, flush=True)
    return {"start": points[low], "worked": worked, "refused": refused}


SKIP_SIGNATURE = "skip_thought_signature_validator"


def has_signature(call):
    extra = call.get("extra_content")
    if not isinstance(extra, dict):
        return False
    google = extra.get("google")
    if not isinstance(google, dict):
        return False
    return bool(google.get("thought_signature"))


# Gemini 3 wants the thought signature it returned on the first function call of every step
# sent back. A call it did not make (failover to another model, a model switch, old history)
# has none, so it gets the bypass value Google documents. Other providers do not know the field.
def sign_calls(messages, model):
    gemini = "gemini" in str(model.get("id") or "").lower()
    last_user = -1
    for index in range(len(messages)):
        if messages[index].get("role") == "user":
            last_user = index
    result = []
    filled = 0
    filled_now = 0
    for index in range(len(messages)):
        message = messages[index]
        calls = message.get("tool_calls")
        if message.get("role") != "assistant" or not calls:
            result.append(message)
            continue
        copy = dict(message)
        fixed = []
        for position in range(len(calls)):
            call = dict(calls[position])
            if not gemini:
                call.pop("extra_content", None)
            elif position == 0 and not has_signature(call):
                call["extra_content"] = {"google": {"thought_signature": SKIP_SIGNATURE}}
                filled = filled + 1
                if index > last_user:
                    filled_now = filled_now + 1
            fixed.append(call)
        copy["tool_calls"] = fixed
        result.append(copy)
    if filled_now > 0:
        print("MODEL SIGNATURE", model.get("key"), "had no thought signature on", filled_now, "call(s) of the current turn; sent the skip value", flush=True)
    return result


async def stream_single(model, messages, tools, on_delta, max_tokens, temperature, stop_flag, attempts, effort="", first_wait=None):
    body = {
        "model": model["id"],
        "messages": for_plain_models(with_cache(sign_calls(clean_messages(messages), model), model), model),
        "stream": True,
        "max_tokens": max_tokens,
        "stream_options": {"include_usage": True},
    }
    if temperature is not None:
        body["temperature"] = temperature
    if effort in ["low", "medium", "high"]:
        if "openrouter" in model["url"]:
            body["reasoning"] = {"effort": effort}
        else:
            body["reasoning_effort"] = effort
    safe_tools = clean_tools(tools)
    if safe_tools:
        body["tools"] = safe_tools
        body["tool_choice"] = "auto"
    last_problem = ""
    told = {"on": False}
    state = {"step": 0}
    attempt = 0
    while attempt < attempts:
        streamed = {"any": False}
        try:
            result = await stream_once(model, body, on_delta, streamed, stop_flag, first_wait)
            return await finish_cut_answer(model, body, on_delta, stop_flag, result)
        except ModelError as problem:
            last_problem = str(problem)
            if streamed["any"]:
                raise
            reason = availability.classify(last_problem)
            if reason == "no_credit":
                room = availability.affordable(last_problem)
                if room >= 1200 and body["max_tokens"] > room and not state.get("afforded"):
                    # The credit left still pays for a shorter answer: ask for one that fits.
                    state["afforded"] = True
                    body["max_tokens"] = int(room * 0.9)
                    print("MODEL CREDIT low, answering shorter", model["key"], body["max_tokens"], flush=True)
                    continue
            if reason in availability.STICKY:
                # No credit, a refused key or a dropped model: retrying or trimming the chat cannot help.
                raise
            if last_problem.startswith("HTTP 400"):
                if not told["on"]:
                    told["on"] = True
                    print("MODEL 400", model["key"], model["id"], "|", body_summary(body), "| tools:", ",".join(tool_names(body.get("tools"))), "| messages:", message_shapes(body.get("messages")), "| raw:", last_problem[:400], flush=True)
                    for tool in body.get("tools") or []:
                        name = (tool.get("function") or {}).get("name") or ""
                        if (name.startswith("my_") or name.startswith("mcp__")) and name not in LOGGED_TOOLS:
                            LOGGED_TOOLS.add(name)
                            print("MODEL 400 user tool", name, json.dumps(tool.get("function", {}).get("parameters"), ensure_ascii=False)[:600], flush=True)
                if "thought_signature" in last_problem:
                    raise ModelError(last_problem)
                label = next_degrade(body, state)
                if label is not None:
                    print("MODEL 400 retrying", label, flush=True)
                    continue
                if not state.get("bisected"):
                    state["bisected"] = True
                    found = None
                    try:
                        found = await find_bad_message(model, body, stop_flag)
                    except Exception as trouble:
                        print("MODEL BISECT failed:", str(trouble)[:200], flush=True)
                    if found is not None and found["worked"] > 2000:
                        LEARNED_CONTEXT[model["key"]] = int(found["worked"] * 0.9)
                        print("MODEL LIMIT learned", model["key"], LEARNED_CONTEXT[model["key"]], flush=True)
                        raise ModelError("Context window limit (" + str(LEARNED_CONTEXT[model["key"]]) + ") exceeded: this chat is longer than " + str(model.get("label") or model["key"]) + " accepts, so it will be compacted.")
                    raise ModelError("This chat has a message the AI provider will not accept, so it cannot continue. Start a new chat, or pick another model. (" + last_problem[:200] + ")")
            if first_wait and status_of(last_problem) in FAILOVER_STATUS:
                # Another model is waiting: move on now instead of retrying this one.
                raise
            if not retryable(last_problem):
                raise
        except (httpx.TransportError, httpx.TimeoutException) as problem:
            last_problem = "Connection problem: " + str(problem)
            if streamed["any"] or first_wait:
                # With a backup model waiting, retrying a silent model only makes the person wait longer.
                raise ModelError(last_problem)
        await asyncio.sleep(min(30, 2 ** attempt * 1.5))
        attempt = attempt + 1
    raise ModelError(last_problem or "The model did not answer.")


async def finish_cut_answer(model, body, on_delta, stop_flag, result):
    # When the connection broke in the middle of a written answer, ask for the rest and stream it
    # straight after what the user already sees, so the reply reads as one piece.
    tries = 0
    while result["finish"] == "interrupted" and not result["tool_calls"] and result["content"].strip() and tries < 2:
        if stop_flag is not None and stop_flag.is_set():
            break
        tries = tries + 1
        more_body = dict(body)
        more_body["messages"] = list(body["messages"]) + [
            {"role": "assistant", "content": result["content"]},
            {"role": "user", "content": CONTINUE_NOTE},
        ]
        try:
            more = await stream_once(model, more_body, on_delta, {"any": False}, stop_flag)
        except (ModelError, httpx.TransportError, httpx.TimeoutException) as problem:
            print("MODEL CONTINUE failed", model.get("key"), str(problem)[:200], flush=True)
            break
        result = {
            "content": result["content"] + more["content"],
            "reasoning": result["reasoning"] + more["reasoning"],
            "tool_calls": more["tool_calls"],
            "usage": {
                "prompt_tokens": result["usage"]["prompt_tokens"] + more["usage"]["prompt_tokens"],
                "completion_tokens": result["usage"]["completion_tokens"] + more["usage"]["completion_tokens"],
                "cached_tokens": result["usage"].get("cached_tokens", 0) + more["usage"].get("cached_tokens", 0),
            },
            "finish": more["finish"],
        }
    if result["finish"] in ("interrupted", "length") and result["tool_calls"]:
        # A tool call cut in half cannot be trusted: drop it, and say which one it was, so the agent writes it in
        # parts instead of sending the same oversized call again.
        kept = []
        cut = []
        for call in result["tool_calls"]:
            text = call["function"].get("arguments") or "{}"
            if valid_json(text):
                kept.append(call)
                continue
            saved = salvage_write(call["function"].get("name"), text)
            if saved is not None:
                # Minutes of writing are not thrown away: the whole lines that arrived are written as the first part
                # of the file, and the tool result tells the model where to go on.
                fixed = dict(call)
                fixed["function"] = dict(call["function"])
                fixed["function"]["arguments"] = json.dumps(saved, ensure_ascii=False)
                kept.append(fixed)
                continue
            found = CUT_PATH.search(text)
            cut.append({"name": call["function"].get("name") or "tool call", "path": found.group(1) if found else "", "chars": len(text)})
        result["tool_calls"] = kept
        if cut:
            result["cut_calls"] = cut
    return result


CUT_PATH = re.compile(r'"(?:path|file_path|filename|file)"\s*:\s*"([^"]{1,300})"')
CUT_CONTENT = re.compile(r'"(?:content|contents|text|code|file_content)"\s*:\s*"')
CUT_APPEND = re.compile(r'"append"\s*:\s*true')
SALVAGE_MIN_LINES = 15


def open_string(text):
    """The decoded value of a JSON string whose closing quote never came (the call was cut inside it)."""
    end = len(text)
    for _ in range(8):
        if end <= 0:
            break
        piece = text[:end]
        # An escape cut in half (a lone backslash, or \u with fewer than four digits) cannot be decoded: drop it.
        piece = re.sub(r'\\u[0-9a-fA-F]{0,3}$', "", piece)
        trailing = len(piece) - len(piece.rstrip("\\"))
        if trailing % 2 == 1:
            piece = piece[:-1]
        try:
            return json.loads('"' + piece + '"')
        except ValueError:
            end = end - 1 if end == len(text) else end - 8
    return ""


def salvage_write(name, text):
    """write_file arguments cut off inside the content: the path and every whole line that arrived, or None."""
    if name != "write_file":
        return None
    path = CUT_PATH.search(text)
    start = CUT_CONTENT.search(text)
    if path is None or start is None or path.start() > start.start():
        return None
    content = open_string(text[start.end():])
    cut = content.rfind("\n")
    if cut <= 0:
        return None
    content = content[:cut + 1]
    if content.count("\n") < SALVAGE_MIN_LINES:
        return None
    saved = {"path": path.group(1), "content": content, "more": True, "_salvaged": True}
    if CUT_APPEND.search(text[:start.start()]):
        saved["append"] = True
    return saved


def valid_json(text):
    try:
        json.loads(text)
        return True
    except ValueError:
        return False


COOLDOWNS = {}
LOGGED_TOOLS = set()
LEARNED_CONTEXT = {}
MIN_ANSWER_ROOM = 1500


def real_context(model):
    size = model.get("context") or 128000
    learned = LEARNED_CONTEXT.get(model["key"])
    if learned and learned < size:
        return learned
    return size


def learn_limit(model, text):
    found = re.search(r"(?:window|context)[^0-9]{0,60}limit[^0-9]{0,6}(\d{4,7})", text, re.IGNORECASE)
    if not found:
        found = re.search(r"maximum context length is (\d{4,7})", text, re.IGNORECASE)
    if not found:
        found = re.search(r"limit \((\d{4,7})\)", text, re.IGNORECASE)
    if found:
        LEARNED_CONTEXT[model["key"]] = int(found.group(1))
        return int(found.group(1))
    return 0


# The largest request a model's provider accepts at all, learned from its refusals. Free tiers cap tokens per
# minute below the size of one agent turn (Groq's free gpt-oss-120b: 8000), so every step was sent there, refused
# and only then sent on to a slower model. Now a request that cannot fit goes straight to a model it fits.
REQUEST_CAP = {}
PER_MINUTE = re.compile(r"(?:tokens per minute|TPM)[^0-9]{0,40}limit[^0-9]{0,4}(\d{3,8})[^0-9]{1,12}requested[^0-9]{0,4}(\d{3,8})", re.I)


def learn_request_cap(model, text):
    found = PER_MINUTE.search(text or "")
    if not found:
        return 0
    cap = int(found.group(1))
    REQUEST_CAP[model["key"]] = cap
    return cap


def fits_request(model, need):
    cap = REQUEST_CAP.get(model["key"])
    return not cap or need + 1500 <= cap


def is_overflow(text):
    lowered = text.lower()
    if status_of(text) == 413:
        return True
    if "context" in lowered and ("length" in lowered or "too long" in lowered or "exceed" in lowered or "maximum" in lowered or "limit" in lowered):
        return True
    return "too many tokens" in lowered or "input and maximum output" in lowered


def tools_size(tools):
    if not tools:
        return 0
    return len(json.dumps(tools)) // 3
FAILOVER_STATUS = [401, 402, 403, 404, 408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529]


def status_of(text):
    if text.startswith("HTTP "):
        digits = text[5:8]
        if digits.isdigit():
            return int(digits)
    return 0


def wait_seconds(text):
    found = re.search(r"retry in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", text)
    if found and (found.group(1) or found.group(2) or found.group(3)):
        hours = int(found.group(1) or 0)
        minutes = int(found.group(2) or 0)
        seconds = float(found.group(3) or 0)
        return int(hours * 3600 + minutes * 60 + seconds) + 1
    status = status_of(text)
    lowered = text.lower()
    if status == 402 or "insufficient" in lowered or "credits" in lowered and status != 429:
        # Out of credit: it will not come back on its own soon.
        return 3600
    if status == 429 and ("per-day" in lowered or "per day" in lowered or "daily" in lowered or "quota" in lowered):
        return 3 * 3600
    if status in [401, 403, 404]:
        return 3600
    if status == 429:
        return 120
    return 45


def cooling(model):
    until = COOLDOWNS.get(model["key"], 0)
    return until > time.time() or availability.unavailable(model["key"])


# Health of each model as an agent: a moving average of "bad turns" (empty answers, tool calls written as text).
# 0 is healthy, 1 is useless. A model above DEMOTE_ABOVE is tried after the healthy ones.
HEALTH = {}
HEALTH_WEIGHT = 0.3
DEMOTE_ABOVE = 0.5


def record_turn(key, good):
    old = HEALTH.get(key, 0.0)
    HEALTH[key] = old + HEALTH_WEIGHT * ((0.0 if good else 1.0) - old)


def health_of(key):
    return HEALTH.get(key, 0.0)


# Tokens a second each model really writes, as a moving average over its answers.
SPEED = {}


def record_speed(key, tokens, seconds):
    if tokens < 80 or seconds <= 0.2:
        return
    rate = tokens / seconds
    old = SPEED.get(key)
    SPEED[key] = rate if old is None else old + 0.3 * (rate - old)


def speed_step(key):
    """0 for unknown or under 25 tokens a second, then one step per doubling."""
    import math
    rate = SPEED.get(key) or 0
    return 0 if rate < 25 else int(math.log2(rate / 25)) + 1


def candidates_for(model):
    # A person's own API never falls back to the server's models: errors with their key should show.
    if model.get("own"):
        return [model]
    result = [model]
    for other in config.MODELS:
        if other["key"] != model["key"]:
            if model.get("plan_scope") == "free":
                from app import pricing
                if pricing.model_tier(other["id"], other) not in ("free", "open"):
                    continue
            result.append(other)
    ready = []
    waiting = []
    for item in result:
        if cooling(item):
            waiting.append(item)
        else:
            ready.append(item)
    # Keep the chosen model first unless it keeps failing as an agent; order the backups by health (stable sort).
    # A model the sequential test has proven capable is not demoted by a short run of bad turns: the moving average
    # alone demotes a model with a 5% failure rate in 9% of 40-turn runs (bench/proofs.py).
    from app.agent import capability
    keep = health_of(model["key"]) <= DEMOTE_ABOVE or capability.verdict(model["key"]) == "capable"
    first = ready[:1] if ready and ready[0]["key"] == model["key"] and keep else []
    rest = ready[len(first):]
    # A stable order for the backups: proven agents first, models failing as agents last, the server's own order
    # inside each group. Sorting by the raw moving average reshuffled the backups after every turn, so one task
    # hopped across many models (each with its own style) and waited for each new one to start.
    rank = {"capable": 0, "unknown": 1, "weak": 2}
    # Inside each group the faster model goes first (in coarse steps, so the order does not shuffle every turn):
    # a backup that writes 300 tokens a second finishes a step before one at 20 has started its thinking.
    rest.sort(key=lambda item: (health_of(item["key"]) > DEMOTE_ABOVE, rank.get(capability.verdict(item["key"]), 1), -speed_step(item["key"])))
    return first + rest + waiting


async def stream_chat(model, messages, tools=None, on_delta=None, max_tokens=16000, temperature=None, stop_flag=None, effort=""):
    if model is None:
        raise ModelError("No AI model is set up. Add LLM_API_KEY and LLM_MODELS to the .env file.")
    need = estimate_tokens(messages) + tools_size(tools)
    if not config.FAILOVER:
        room = real_context(model) - need - 500
        try:
            answer = await stream_single(model, messages, tools, on_delta, fit_output(max_tokens, room), temperature, stop_flag, 5, effort)
        except ModelError as problem:
            availability.mark(model["key"], availability.classify(str(problem)), str(problem))
            raise
        availability.clear(model["key"])
        return answer
    options = candidates_for(model)
    held = availability.state(model["key"])
    last = None
    shown = {"any": False}

    async def watched(kind, data):
        shown["any"] = True
        if on_delta:
            await on_delta(kind, data)

    for position in range(len(options)):
        item = options[position]
        last_one = position == len(options) - 1
        if cooling(item) and not last_one:
            continue
        room = real_context(item) - need - 500
        if room < MIN_ANSWER_ROOM and not last_one:
            continue
        if not fits_request(item, need) and not last_one:
            continue
        if item["key"] != model["key"] and on_delta:
            # Tell the person now, not after the whole answer, so a long wait has a reason.
            held = availability.state(model["key"]) or held
            await on_delta("switch", {"label": item.get("label") or item["key"], "from": model.get("label") or model["key"], "reason": availability.note_for(model, held) if held else ""})
        try:
            began = time.time()
            answer = await stream_single(item, messages, tools, watched, fit_output(max_tokens, room), temperature, stop_flag, 5 if last_one else 2, effort, None if last_one else BACKUP_WAIT)
            record_speed(item["key"], (answer.get("usage") or {}).get("completion_tokens") or 0, time.time() - began)
            availability.clear(item["key"])
            answer["model_key"] = item["key"]
            if item["key"] != model["key"]:
                answer["switched_to"] = item["label"]
            return answer
        except ModelError as problem:
            last = problem
            text = str(problem)
            moving_on = False
            reason = availability.classify(text)
            if reason and not is_overflow(text):
                availability.mark(item["key"], reason, text)
            if reason in availability.STICKY and not last_one:
                COOLDOWNS[item["key"]] = time.time() + availability.HOLD[reason]
                print("MODEL FAILOVER unavailable", item["key"], reason, text[:160], flush=True)
                moving_on = True
            elif learn_request_cap(item, text):
                print("MODEL FAILOVER request too large for its per-minute limit", item["key"], REQUEST_CAP.get(item["key"]), flush=True)
                moving_on = not last_one
            elif is_overflow(text):
                learn_limit(item, text)
                moving_on = not last_one
            elif (text.startswith("Connection problem") or text.startswith("Provider error")) and not last_one:
                COOLDOWNS[item["key"]] = time.time() + 600
                print("MODEL FAILOVER unreachable", item["key"], text[:160], flush=True)
                moving_on = True
            elif status_of(text) in FAILOVER_STATUS and not last_one:
                COOLDOWNS[item["key"]] = time.time() + wait_seconds(text)
                print("MODEL FAILOVER", item["key"], text[:160], flush=True)
                moving_on = True
            if not moving_on:
                raise
            if shown["any"] and on_delta:
                # The half answer from the failed model must not stay on screen next to the new one.
                await on_delta("reset", None)
            shown["any"] = False
    if last is not None:
        raise last
    raise ModelError("The model did not answer.")


def default_temperature(model, rtl=False):
    """Sampling for agent turns. Open-weight models served cheaply drift at the providers' default of 1.0: in
    Persian they drop Chinese, Hindi and Cyrillic words into sentences and loop in their thinking. A cooler
    setting keeps them on track; closed models and a person's own key keep the provider's default."""
    if not model or model.get("own"):
        return None
    from app import pricing
    lowered = (model.get("id") or "").lower()
    if "gemini" in lowered or pricing.model_tier(model.get("id", ""), model) not in ("free", "open"):
        return None
    return 0.5 if rtl else 0.6


def fit_output(max_tokens, room):
    if room >= max_tokens:
        return max_tokens
    if room < 512:
        return 512
    return room


def retryable(text):
    for status in RETRY_STATUS:
        if text.startswith("HTTP " + str(status)):
            return True
    return False


FIRST_WAIT = int(config.text("STREAM_FIRST_SECONDS", "240") or 240)
IDLE_WAIT = int(config.text("STREAM_IDLE_SECONDS", "40") or 40)
# When another model can take over, a model that has not started answering is given up on sooner.
BACKUP_WAIT = int(config.text("STREAM_BACKUP_SECONDS", "45") or 45)
CONNECT_WAIT = int(config.text("STREAM_CONNECT_SECONDS", "8") or 8)
CONTINUE_NOTE = "Your last message was cut off by a connection problem. Continue exactly where it stopped, without repeating anything and without saying that you are continuing."


class StreamStopped(Exception):
    pass


async def next_line(lines, waited, stop_flag):
    # Waits for the next line, but notices the stop button and a silent provider within a second.
    task = asyncio.ensure_future(lines.__anext__())
    spent = 0
    while True:
        finished, _ = await asyncio.wait({task}, timeout=1)
        if finished:
            return task.result()
        spent = spent + 1
        if stop_flag is not None and stop_flag.is_set():
            task.cancel()
            raise StreamStopped()
        if spent >= waited:
            task.cancel()
            raise asyncio.TimeoutError()


async def stream_once(model, body, on_delta, streamed, stop_flag, first_wait=None):
    content = []
    reasoning = []
    calls = {}
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "cached_tokens": 0}
    finish = ""
    ended = {"done": False}
    last_index = 0
    timeout = httpx.Timeout(connect=CONNECT_WAIT, read=(first_wait or max(FIRST_WAIT, IDLE_WAIT)) + 5, write=60, pool=20)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("POST", model["url"] + "/chat/completions", headers=headers_for(model), json=body) as response:
            if response.status_code != 200:
                raw = await response.aread()
                raise ModelError("HTTP " + str(response.status_code) + ": " + raw.decode("utf-8", "replace")[:600])
            lines = response.aiter_lines().__aiter__()
            while True:
                # A provider can stall in the middle of an answer. Waiting minutes for it leaves the
                # chat frozen, so a long silence after the answer started counts as a broken stream.
                try:
                    line = await next_line(lines, IDLE_WAIT if streamed["any"] else (first_wait or FIRST_WAIT), stop_flag)
                except StopAsyncIteration:
                    if streamed["any"] and not finish and not ended["done"]:
                        # The provider hung up without saying the answer was finished: treat it as cut,
                        # so the rest is asked for instead of leaving a half answer.
                        finish = "interrupted"
                        print("MODEL STREAM closed early", model.get("key"), flush=True)
                    break
                except StreamStopped:
                    finish = "stopped"
                    break
                except (asyncio.TimeoutError, httpx.TransportError, httpx.TimeoutException) as problem:
                    if streamed["any"]:
                        finish = "interrupted"
                        print("MODEL STREAM interrupted", model.get("key"), type(problem).__name__, flush=True)
                        break
                    if isinstance(problem, asyncio.TimeoutError):
                        raise httpx.ReadTimeout("The model did not start answering in time.")
                    raise
                if stop_flag is not None and stop_flag.is_set():
                    finish = "stopped"
                    break
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    ended["done"] = True
                    break
                try:
                    packet = json.loads(data)
                except ValueError:
                    continue
                if packet.get("error"):
                    error = packet["error"]
                    if isinstance(error, dict):
                        error = error.get("message") or json.dumps(error)
                    raise ModelError("Provider error: " + str(error)[:600])
                if packet.get("usage"):
                    found = packet["usage"]
                    usage["prompt_tokens"] = found.get("prompt_tokens") or usage["prompt_tokens"]
                    usage["completion_tokens"] = found.get("completion_tokens") or usage["completion_tokens"]
                    details = found.get("prompt_tokens_details") or {}
                    usage["cached_tokens"] = details.get("cached_tokens") or found.get("cache_read_input_tokens") or usage.get("cached_tokens", 0)
                choices = packet.get("choices") or []
                if len(choices) == 0:
                    continue
                choice = choices[0]
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
                delta = choice.get("delta") or {}
                think = delta.get("reasoning") or delta.get("reasoning_content") or ""
                if think:
                    streamed["any"] = True
                    reasoning.append(think)
                    if on_delta:
                        await on_delta("reasoning", think)
                piece = delta.get("content")
                if piece:
                    streamed["any"] = True
                    content.append(piece)
                    if on_delta:
                        await on_delta("text", piece)
                for call in delta.get("tool_calls") or []:
                    streamed["any"] = True
                    index = call.get("index")
                    if index is None:
                        index = last_index
                        if call.get("id") and last_index in calls and calls[last_index]["id"] and calls[last_index]["id"] != call["id"]:
                            index = last_index + 1
                    last_index = index
                    if index not in calls:
                        calls[index] = {"id": "", "type": "function", "function": {"name": "", "arguments": ""}}
                    slot = calls[index]
                    if call.get("id"):
                        slot["id"] = call["id"]
                    if call.get("extra_content"):
                        slot["extra_content"] = call["extra_content"]
                    function = call.get("function") or {}
                    if function.get("name"):
                        slot["function"]["name"] = slot["function"]["name"] + function["name"]
                        if on_delta:
                            await on_delta("tool_name", {"index": index, "id": slot["id"], "name": slot["function"]["name"]})
                    if function.get("arguments"):
                        piece_args = function["arguments"]
                        if not isinstance(piece_args, str):
                            piece_args = json.dumps(piece_args, ensure_ascii=False)
                        slot["function"]["arguments"] = slot["function"]["arguments"] + piece_args
                        if on_delta:
                            await on_delta("tool_args", {"index": index, "id": slot["id"], "name": slot["function"]["name"], "delta": piece_args})
    tool_calls = []
    for index in sorted(calls.keys()):
        slot = calls[index]
        if slot["function"]["name"] == "":
            continue
        if slot["id"] == "":
            slot["id"] = "call_" + str(index) + "_" + str(len(tool_calls))
        tool_calls.append(slot)
    if usage["prompt_tokens"] == 0:
        usage["prompt_tokens"] = estimate_tokens(body["messages"])
    if usage["completion_tokens"] == 0:
        usage["completion_tokens"] = (len("".join(content)) + len("".join(reasoning))) // 4
    return {
        "content": "".join(content),
        "reasoning": "".join(reasoning),
        "tool_calls": tool_calls,
        "usage": usage,
        "finish": finish,
    }


def estimate_tokens(messages):
    total = 0
    for message in messages:
        content = message.get("content")
        if isinstance(content, str):
            total = total + len(content)
        elif isinstance(content, list):
            for part in content:
                if part.get("type") == "text":
                    total = total + len(part.get("text", ""))
                else:
                    total = total + 3000
        for call in message.get("tool_calls") or []:
            total = total + len(call["function"].get("arguments") or "")
    return total // 3


async def ask(messages, model=None, max_tokens=2000):
    chosen = model or config.small_model()
    result = await stream_chat(chosen, messages, max_tokens=max_tokens, temperature=0.3)
    return result["content"].strip()
