"""Eyes for a model that cannot see.

A text-only model that takes a screenshot only gets the page's text back. In a real run a Persian shop looked like
raw HTML for three hundred steps: the agent took 38 screenshots, every text was on the page, and it kept saying the
design was professional. When the working model has no vision, a vision model looks at the picture and describes it
in words, plainly and critically, so the working model learns what a person would see.

Which model looks: the person's setting "vision_model", else the server's VISION_MODEL, else the first vision model
among the person's own models, else the first server vision model their plan allows. None found: no description,
and the caller says so."""
import os

from app import config, db, plans, providers

PROMPT = ("You are the eyes of a software agent that cannot see images. Below is a screenshot of a page it built"
          "{where}. Describe what a visitor sees, so the agent can fix it. Be concrete and critical, not polite. Cover: "
          "1) does the page look designed (spacing, columns, cards, styled buttons) or like unstyled HTML stacked down one side; "
          "2) layout per section: how many columns, alignment, anything overlapping, cut off, far too big or too small; "
          "3) images: present, missing, empty grey boxes, broken, stretched; "
          "4) text: readable, contrast, language and direction (right-to-left for Persian/Arabic); "
          "5) the three most important problems, most serious first. "
          "No praise, no preamble, at most 220 words.")


READ_PROMPT = ("You are the eyes of a software agent that cannot see images. Below is {what}. "
               "First transcribe ALL of its text exactly as written, in its original language and script, keeping the reading order "
               "and structure: headings, numbered questions with their options, tables as rows separated by |, form fields with their values. "
               "Mark anything you cannot read as [unclear]. Then, under the heading 'Pictures:', describe each figure, diagram, chart or photo "
               "in one or two sentences, with the numbers or labels it shows. Do not answer questions, summarise or add anything that is not there.")


def model_for(run, allow_self=False):
    if getattr(run, "vision", False):
        if allow_self and getattr(run, "model", None):
            return run.model
        return None
    user = run.user or {}
    settings = db.load_json(user.get("settings"), {})
    wanted = str(settings.get("vision_model") or os.environ.get("VISION_MODEL", "")).strip()
    own = []
    try:
        own = providers.user_models(user.get("id")) if user.get("id") else []
    except Exception:
        own = []
    pool = own + list(config.MODELS)
    if wanted:
        for model in pool:
            if model.get("vision") and wanted in (model.get("key"), model.get("id")):
                return model
    for model in own:
        if model.get("vision"):
            return model
    for model in config.MODELS:
        if model.get("vision") and plans.allows(user, model):
            return model
    return None


async def transcribe(run, image, what="an image the user gave"):
    """Exact text and a short picture description for an image or scanned page (a data: URL).
    Returns (text, model label) or ("", "") when no vision model is available or the call fails."""
    model = model_for(run, allow_self=True)
    if model is None or not image:
        return "", ""
    from app.agent import llm, runs
    messages = [{"role": "user", "content": [
        {"type": "text", "text": READ_PROMPT.format(what=what)},
        {"type": "image_url", "image_url": {"url": image}},
    ]}]
    try:
        answer = await llm.stream_chat(model, messages, tools=None, max_tokens=3000, temperature=0.1, stop_flag=getattr(run, "stop_flag", None))
    except Exception:
        return "", ""
    usage = answer.get("usage") or {}
    run.tokens_in = getattr(run, "tokens_in", 0) + usage.get("prompt_tokens", 0)
    run.tokens_out = getattr(run, "tokens_out", 0) + usage.get("completion_tokens", 0)
    answer.setdefault("model_key", model["key"])
    try:
        runs.charge(run, answer)
    except Exception:
        pass
    return (answer.get("content") or "").strip(), model.get("label", "a vision model")


async def describe(run, image, where=""):
    """Words for a screenshot (a data: URL), or "" when no vision model is available or the call fails."""
    model = model_for(run)
    if model is None or not image:
        return ""
    from app.agent import llm, runs
    messages = [{"role": "user", "content": [
        {"type": "text", "text": PROMPT.format(where=(" (" + where + ")") if where else "")},
        {"type": "image_url", "image_url": {"url": image}},
    ]}]
    try:
        answer = await llm.stream_chat(model, messages, tools=None, max_tokens=700, stop_flag=getattr(run, "stop_flag", None))
    except Exception:
        return ""
    usage = answer.get("usage") or {}
    run.tokens_in = getattr(run, "tokens_in", 0) + usage.get("prompt_tokens", 0)
    run.tokens_out = getattr(run, "tokens_out", 0) + usage.get("completion_tokens", 0)
    answer.setdefault("model_key", model["key"])
    try:
        runs.charge(run, answer)
    except Exception:
        pass
    text = (answer.get("content") or "").strip()
    return text and ("What the page looks like (described by " + model.get("label", "a vision model") + ", because your model cannot see images):\n" + text)
