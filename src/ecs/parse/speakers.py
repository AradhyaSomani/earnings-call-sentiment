"""Split transcript text into speaker turns, find the start of Q&A, and assign roles."""

import re
from collections import Counter
from dataclasses import dataclass

# "Moderator:", "Salil Parekh:", "Mr. A. B. Rao – CFO:", "Ankur Rudra, JP Morgan:"
_TITLE = r"(?:(?:Mr|Ms|Mrs|Dr)\.?\s+)?"
_WORD = r"(?:[A-Z][\w.'’&-]*|&|of|and|the|\([A-Z][^)]*\))"
LABEL = re.compile(
    rf"^(?P<label>{_TITLE}{_WORD}(?:[ ,–-]+{_WORD}){{0,9}})\s*:(?:\s+(?P<rest>.*))?$"
)
_MODERATOR = re.compile(r"\b(moderator|operator)\b|^host$", re.I)
_ANONYMOUS_ANALYST = {"participant", "analyst", "unidentified analyst", "unidentified participant"}
# "On Costs: ..." is a heading inside a speech.
_HEADING = re.compile(r"^(on|in|for|the|our|and|but|so|now|coming|moving|key|as|to|with)\b", re.I)
_NOT_SPEAKERS = {"note", "disclaimer", "date", "subject", "sub", "ref", "time", "management"}


# "The first question is from the line of ...", "We will now begin the question-and-answer session".
# The opening greeting ("there will be an opportunity to ask questions") must not match.
_QA_PROMPT = re.compile(
    r"\b(first|next) question\b"
    r"|\b(now|will) (begin|start|open|move to|proceed (to|with)) (with )?the (q ?& ?a|question)",
    re.I,
)
_QA_HEADING = re.compile(r"^(questions? (&|and) answers?|q ?& ?a)( session)?\s*:?$", re.I)
_BULLET = re.compile(r"^\s*[−•▪➢\uf02d\uf0b7\uf0a7\uf0d8-]\s*")
# A broker that hosts the call introduces it, and is neither management nor an analyst asking.
_BROKER = re.compile(
    r"\b(securities|broking|brokers?|research|equities|stock|capital markets|lilladher)\b", re.I
)
_HAND_BACK = re.compile(r"\bclosing (comment|remark)|\bhand (the )?(call|conference|over)", re.I)
_CLOSING = re.compile(r"\bconclude|\bdisconnect\b", re.I)
_ANALYST_LIST = re.compile(
    r"^\W*(analysts?|(conference call|external) participants)\b", re.I | re.M
)


@dataclass
class Turn:
    seq_no: int
    speaker: str
    role: str
    text: str


@dataclass
class Call:
    turns: list[Turn]
    qa_start: int | None  # index into turns; None when no Q&A prompt was found


def _key(name: str) -> str:
    """Name without title, firm or punctuation, for matching."""
    name = re.split(r"\s+[–-]\s+|,", name)[0]
    name = re.sub(r"\b(mr|ms|mrs|dr)\b\.?", " ", name, flags=re.I)
    return " ".join(re.sub(r"[^a-z ]", " ", name.lower()).split())


def _normalise_bullets(text: str) -> str:
    """Handle the bulleted layout (Mahindra): '− Dr. A. Rao – CEO, Example' / 'Group:'."""
    lines = text.splitlines()
    if not any(_BULLET.match(ln) and re.search(r"moderator\s*:", ln, re.I) for ln in lines):
        return text
    out, i = [], 0
    while i < len(lines):
        line = _BULLET.sub("", lines[i]).strip()
        following = lines[i + 1].strip() if i + 1 < len(lines) else ""
        # A long label wraps, leaving only its last words and the colon on the next line.
        wrapped = _BULLET.match(lines[i]) and following.endswith(":") and len(following) < 40
        if wrapped and LABEL.match(f"{line} {following}"):
            line, i = f"{line} {following}", i + 1
        out.append(line)
        i += 1
    return "\n".join(out)


def _label_standalone_names(text: str) -> str:
    """Rewrite the layout where a speaker's name sits alone on a line (Infosys) as 'Name:'.

    Names come from the participant list just before the first bare 'Moderator' line. Anything
    before that list, such as a press conference in the same PDF, is dropped.
    """
    lines = [ln.strip() for ln in text.splitlines()]
    if any(re.match(r"(moderator|operator)\s*:", ln, re.I) for ln in lines):
        return text
    first = next((i for i, ln in enumerate(lines) if ln.lower() in ("moderator", "operator")), None)
    if first is None:
        return text
    heads = [i for i, ln in enumerate(lines[:first]) if re.search(r"participants:?$", ln, re.I)]
    if not heads:
        return text
    names = {ln for ln in lines[heads[-1] + 1 : first] if LABEL.match(f"{ln}:")}
    names |= {"Moderator", "Operator"}
    body = [f"{ln}:" if ln in names else ln for ln in lines[first:]]
    return "\n".join(lines[heads[-1] : first] + body)


def _openers(text: str) -> set[str]:
    """Labels that can start the call: the moderator's, and anyone who speaks both before and
    after the first moderator label (or at least twice, when there is none)."""
    matches = [m for ln in text.splitlines() if (m := LABEL.match(ln.strip()))]
    labels = [m["label"] for m in matches if not (m["rest"] or "").isupper()]
    moderators = {label for label in labels if _MODERATOR.search(label)}
    first = next((i for i, label in enumerate(labels) if label in moderators), None)
    if first is not None:
        return moderators | {x for x in labels[:first] if x in labels[first:] and " " in x}
    return {label for label, n in Counter(labels).items() if n > 1 and " " in label}


def _label_name_and_firm(text: str) -> str:
    """Add the colon to 'Asha Rao – Moderator' lines (Airtel), which stand alone on a line."""
    lines = [ln.strip() for ln in text.splitlines()]
    if not any(re.search(r"\s[–-]\s*(moderator|operator)$", ln, re.I) for ln in lines):
        return text
    names = Counter(
        ln for ln in lines if re.search(r"\S\s+[–-]\s+\S", ln) and LABEL.match(f"{ln}:")
    )
    # The participant list has each line once, so only repeated lines are speaker labels.
    speakers = {ln for ln, n in names.items() if n > 1 or _MODERATOR.search(ln)}
    first = next(i for i, ln in enumerate(lines) if ln in speakers and _MODERATOR.search(ln))
    # Speakers heard once are caught by their name when they are on the participant list.
    listed = {_key(ln) for ln in lines[:first] if LABEL.match(f"{ln}:")}
    speakers |= {ln for ln in names if _key(ln) in listed}
    return "\n".join(lines[:first] + [f"{ln}:" if ln in speakers else ln for ln in lines[first:]])


def _split(text: str) -> tuple[str, list[Turn], int | None]:
    """Return the cover (everything before the first moderator label), the turns, and the
    index of the first turn under a printed "Question and answer" heading, if there is one."""
    qa_heading = None
    cover: list[str] = []
    turns: list[Turn] = []
    openers = _openers(text)
    for line in map(str.strip, text.splitlines()):
        if turns and _QA_HEADING.match(line):
            qa_heading = len(turns)
            continue
        match = LABEL.match(line)
        label = match["label"] if match else None
        if label and _HEADING.match(label):
            label = None
        if label and label.lower() in _NOT_SPEAKERS:
            if label.lower() == "disclaimer" and turns and _CLOSING.search(turns[-1].text):
                break
            label = None
        # "MODERATOR: MR. X - BROKER" on the cover names the host; it is not a turn.
        on_cover = label and (match["rest"] or "").isupper()
        if not turns and (not label or on_cover or label not in openers):
            cover.append(line)
        elif label:
            turns.append(Turn(len(turns) + 1, label, "unknown", match["rest"] or ""))
        else:
            turns[-1].text = f"{turns[-1].text} {line}".strip()
    return "\n".join(cover), turns, qa_heading


def _normalise_layout(text: str) -> str:
    """Rewrite every known layout as 'Name: text' lines. Each step leaves other layouts alone."""
    return _label_name_and_firm(_label_standalone_names(_normalise_bullets(text)))


def parse_call(text: str) -> Call:
    """Roles: company speakers are named on the cover or speak before Q&A; the rest are analysts.

    Investor-relations hosts are often missing from the cover, hence the second condition.
    Without a Q&A prompt the two groups can't be told apart, so unlisted speakers stay 'unknown'.
    """
    cover, turns, qa_start = _split(_normalise_layout(text))
    analysts = _ANALYST_LIST.search(cover)
    listed = f" {_key_text(cover[: analysts.start()] if analysts else cover)} "
    # A company host reads out the prompts when the moderator does not.
    if qa_start is None:
        prompts = [i for i, t in enumerate(turns) if _QA_PROMPT.search(t.text)]
        by_moderator = [i for i in prompts if _MODERATOR.search(turns[i].speaker)]
        qa_start = next(iter(by_moderator or prompts), None)
    named_moderator = re.search(r"^moderators?\s*:(.*)$", cover, re.I | re.M)
    moderator_line = f" {_key_text(named_moderator[1])} " if named_moderator else ""
    hosts = {_key(t.speaker) for t in turns[:qa_start]} if qa_start is not None else set()
    roles: dict[str, str] = {}
    for i, turn in enumerate(turns):
        name = _key(turn.speaker)
        if _MODERATOR.search(turn.speaker) or f" {name} " in moderator_line:
            turn.role = "moderator"
        elif name in _ANONYMOUS_ANALYST:
            turn.role = "analyst"
        elif i < (qa_start or 0) and _hosted_by_broker(turn.speaker, name, cover):
            turn.role = "moderator"
        elif name in hosts or f" {name} " in listed:
            turn.role = "management"
        elif qa_start is not None:
            turn.role = roles.setdefault(name, _role_in_qa(turns, i, name))
    return Call(turns, qa_start)


def _role_in_qa(turns: list[Turn], i: int, name: str) -> str:
    """Role of someone first heard at turn i of the Q&A who is not on the participant list.

    Moderators introduce analysts, so an analyst is named in the hand-over or is at least the
    next to speak. Executives who join in to answer are neither.
    """
    moderated = [t for t in turns if _MODERATOR.search(t.speaker)]
    if len(moderated) < 3:
        return "analyst"  # nobody introduces speakers, so there is nothing to go on
    tokens = {w for w in name.split() if len(w) > 2}
    for t in moderated:
        for m in re.finditer(r"\b(?:question|line of|next is|go to)\b(.{0,120})", t.text, re.I):
            if tokens and tokens <= set(_key_text(m[1]).split()):
                return "analyst"
    previous = turns[i - 1]
    if _MODERATOR.search(previous.speaker) and not _HAND_BACK.search(previous.text):
        return "analyst"
    return "management"


def _hosted_by_broker(label: str, name: str, cover: str) -> bool:
    """The label or the speaker's line on the cover names a brokerage."""
    lines = [ln for ln in cover.splitlines() if name and name in _key_text(ln)]
    return any(_BROKER.search(text) for text in [label, *lines])


def _key_text(text: str) -> str:
    return " ".join(re.sub(r"[^a-z ]", " ", text.lower().replace("\n", " ")).split())
