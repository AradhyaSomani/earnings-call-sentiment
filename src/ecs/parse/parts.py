"""Keep the analyst call when one PDF also holds a press call or a second copy.

ICICI Bank and Bank of Baroda file both calls together, in either order. Infosys does too, but
its layout, with names alone on a line, is cut to the analyst call in `speakers`.
"""

import re

_START = re.compile(
    r"^(?:moderator\s*:\s*)?(?:ladies and gentlemen,? )?(?:good (?:day|morning|afternoon|evening))?"
    r"[^.:]{0,40}\bwelcome (?:you all )?to (?!this|you|all)"
    r"|^analyst call on .{8,30}: opening remarks",
    re.I,
)
_GREETING = re.compile(r"^(moderator\s*:|ladies and gentlemen|good |analyst call on)", re.I)
_PRESS = re.compile(
    r"\bfrom (?:the )?(?:times of india|economic times|et ?bfsi|et now|cnbc|ndtv|reuters|bloomberg"
    r"|press trust|pti|mint|business ?line|business standard|financial express|hindu|informist"
    r"|cogencis|money ?control|dow jones|deccan|zee|the telegraph|outlook|fortune|news)",
    re.I,
)
_BROKER = re.compile(
    r"\bfrom (?:the )?[\w&. ]{0,30}(?:securities|capital|research|equities|broking|asset|mutual"
    r"|insurance|jefferies|morgan|goldman|clsa|macquarie|nomura|ubs|citi|hsbc|bernstein|nuvama)",
    re.I,
)
_HEADING = re.compile(
    r"^[A-Z][\w&. ]{2,40} (?:media|press|analysts?) (?:meet|conference|call) for (?:the )?quarter",
    re.I,
)
_REMARKS = re.compile(r"^((?:M[rs]+\. )?[A-Z]\w+)[’']s opening remarks:?$", re.I)
_MEDIA_MEET = re.compile(r"\b(media|press) (meet|conference|call|interaction)", re.I)
_ANALYST_MEET = re.compile(r"\banalysts?.? (meet|conference|call)", re.I)
MIN_LINES = 40


def split_calls(text: str) -> tuple[str, list[str]]:
    """The cover and the text of each call; one call when no second greeting is found."""
    lines = [ln.strip() for ln in text.splitlines()]
    starts: list[int] = []
    for i, line in enumerate(lines):
        if starts and i - starts[-1] < MIN_LINES:
            continue
        opening = " ".join(lines[i : i + 3])
        if i and _HEADING.match(line):
            starts.append(i)
        elif _GREETING.match(line) and _START.match(re.sub(r"\s+", " ", opening)):
            alone = i and lines[i - 1].lower() in ("moderator:", "moderator")
            starts.append(i - 1 if alone else i)
    if starts and starts[0] > 0.15 * len(lines):  # the first call began without a greeting
        starts.insert(0, 0)
    if len(starts) < 2:
        return "", [text]
    ends = [*starts[1:], len(lines)]
    calls = ["\n".join(lines[a:b]) for a, b in zip(starts, ends, strict=True)]
    return "\n".join(lines[: starts[0]]), calls


def _for_press(call: str) -> bool:
    opening = " ".join(call.split()[:60])
    if _MEDIA_MEET.search(opening) or _ANALYST_MEET.search(opening):
        return bool(_MEDIA_MEET.search(opening))
    return len(_PRESS.findall(call)) > len(_BROKER.findall(call))


def only_press(call: str) -> bool:
    """Whether a parsed call, without its cover, is one where only journalists ask."""
    if _MEDIA_MEET.search(" ".join(call.split()[:40])):
        return _for_press(call)
    press = len(_PRESS.findall(call))
    return press >= 5 and press > 2 * len(_BROKER.findall(call))


def _name_remarks(text: str) -> str:
    """Turn a heading such as "Anindya's opening remarks" into a speaker label."""
    return "\n".join(f"{m[1]}:" if (m := _REMARKS.match(ln)) else ln for ln in text.splitlines())


def analyst_call(text: str) -> str:
    """The text without a press call. Two analyst calls are kept as they are, unless the second
    opens with the same words, in which case it is a copy."""
    if re.search(r"^moderator$", text, re.I | re.M):
        return text
    cover, calls = split_calls(text)
    if len(calls) < 2:
        return _name_remarks(text)
    kept = [c for c in calls if not _for_press(c)]
    if len(kept) == len(calls):
        head = " ".join(kept[0].split()[:40])
        kept = [kept[0], *(c for c in kept[1:] if " ".join(c.split()[:40]) != head)]
        if len(kept) == len(calls):
            return _name_remarks(text)
    kept = kept or [max(calls, key=lambda c: len(_BROKER.findall(c)) - len(_PRESS.findall(c)))]
    body = []
    for line in "\n".join(kept).splitlines():
        if re.match(r"(analyst call on|ladies and gentlemen)\b", line, re.I) and _START.match(line):
            line = f"Moderator: {line}"
        body.append(line)
    return _name_remarks("\n".join([cover, *body]))
