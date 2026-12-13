"""Signs that a model's stream has gone bad while it is still streaming, so the turn can be stopped and asked again
instead of paid for and waited on to the end.

Two failures seen on cheap open-model hosts:
- a loop: the model repeats the same few characters or the same sentence until it runs out of tokens (one
  thinking stream ended in thousands of "\\|none" and took two minutes; another repeated "rewrite the whole file"
  in a dozen ways without ever calling a tool);
- stray alphabets inside a file it writes in Persian (Chinese, Hindi, Cyrillic words in the middle of sentences),
  which then took sixteen edits to clean up by hand.
"""
import re

TAIL = 1500


def repeated_unit(text, min_reps, min_cover):
    """The repeating unit when the end of text is one short piece repeated back to back, else ""."""
    tail = text[-TAIL:]
    size = len(tail)
    if size < min_cover:
        return ""
    for period in range(1, 121):
        if period * min_reps > size:
            break
        unit = tail[size - period:]
        reps = 1
        pos = size - period
        while pos - period >= 0 and tail[pos - period:pos] == unit:
            reps = reps + 1
            pos = pos - period
        if reps >= min_reps and reps * period >= min_cover:
            # Rules, dividers and indentation are formatting, not a loop.
            if unit.strip(" \t\n\r-=_*#.|~+") == "":
                continue
            return unit
    return ""


SENTENCE_END = re.compile(r"(?<=[.!?؟۔])\s+|\n+")


def repeated_sentence(text, times=4, window=6000):
    """A sentence (30 characters or more) said `times` times or more in the last `window` characters."""
    seen = {}
    for sentence in SENTENCE_END.split(text[-window:]):
        sentence = re.sub(r"\s+", " ", sentence).strip()
        if len(sentence) < 30:
            continue
        seen[sentence] = seen.get(sentence, 0) + 1
        if seen[sentence] >= times:
            return sentence
    return ""


def thinking_loops(text):
    """Thinking or a written answer that is going round in circles."""
    return bool(repeated_unit(text, 12, 300) or repeated_sentence(text))


def arguments_loop(text):
    """Tool arguments (often a whole file) stuck on one piece. Real files repeat too (rows of zeros, table cells),
    so this needs a long, exact run before it counts."""
    return bool(repeated_unit(text, 60, 1500))


class Watch:
    """Checks a growing stream every `every` characters, so the check costs little on long answers."""

    def __init__(self, every=400):
        self.text = ""
        self.checked = 0
        self.every = every

    def add(self, piece):
        self.text = self.text + (piece or "")
        if len(self.text) - self.checked < self.every:
            return False
        self.checked = len(self.text)
        return True
