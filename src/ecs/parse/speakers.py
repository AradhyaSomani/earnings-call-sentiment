"""Split transcript text into speaker turns, find the start of Q&A, and assign roles."""

import re
from dataclasses import dataclass

# "Moderator:", "Salil Parekh:", "Mr. A. B. Rao – CFO:", "Ankur Rudra, JP Morgan:"
_TITLE = r"(?:(?:Mr|Ms|Mrs|Dr)\.?\s+)?"
_WORD = r"(?:[A-Z][\w.'’&-]*|&|of|and|the|\([A-Z][^)]*\))"
LABEL = re.compile(
    rf"^(?P<label>{_TITLE}{_WORD}(?:[ ,–-]+{_WORD}){{0,9}})\s*:(?:\s+(?P<rest>.*))?$"
)
_MODERATOR = re.compile(r"^(moderator|operator)\b", re.I)
_ANONYMOUS_ANALYST = {"participant", "analyst", "unidentified analyst", "unidentified participant"}
_NOT_SPEAKERS = {"note", "disclaimer", "date", "subject", "sub", "ref", "time", "management"}


# "The first question is from the line of ...", "We will now begin the question-and-answer session".
# The opening greeting ("there will be an opportunity to ask questions") must not match.
_QA_PROMPT = re.compile(
    r"\b(first|next) question\b"
    r"|\b(now|will) (begin|start|open|move to|proceed (to|with)) (with )?the (q ?& ?a|question)",
    re.I,
)
_QA_HEADING = re.compile(r"^questions? (&|and) answers?( session)?\s*:?$", re.I)
_BULLET = re.compile(r"^\s*[−•▪]\s*")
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


def _split(text: str) -> tuple[str, list[Turn], int | None]:
    """Return the cover (everything before the first moderator label), the turns, and the
    index of the first turn under a printed "Question and answer" heading, if there is one."""
    qa_heading = None
    cover: list[str] = []
    turns: list[Turn] = []
    for line in map(str.strip, text.splitlines()):
        if turns and _QA_HEADING.match(line):
            qa_heading = len(turns)
            continue
        match = LABEL.match(line)
        label = match["label"] if match else None
        if label and label.lower() in _NOT_SPEAKERS:
            if label.lower() == "disclaimer" and turns and _CLOSING.search(turns[-1].text):
                break
            label = None
        if not turns and not (label and _MODERATOR.match(label)):
            cover.append(line)
        elif label:
            turns.append(Turn(len(turns) + 1, label, "unknown", match["rest"] or ""))
        else:
            turns[-1].text = f"{turns[-1].text} {line}".strip()
    return "\n".join(cover), turns, qa_heading


def parse_call(text: str) -> Call:
    """Roles: company speakers are named on the cover or speak before Q&A; the rest are analysts.

    Investor-relations hosts are often missing from the cover, hence the second condition.
    Without a Q&A prompt the two groups can't be told apart, so unlisted speakers stay 'unknown'.
    """
    cover, turns, qa_start = _split(_label_standalone_names(_normalise_bullets(text)))
    analysts = _ANALYST_LIST.search(cover)
    listed = f" {_key_text(cover[: analysts.start()] if analysts else cover)} "
    if qa_start is None:
        prompts = (
            i
            for i, t in enumerate(turns)
            if _MODERATOR.match(t.speaker) and _QA_PROMPT.search(t.text)
        )
        qa_start = next(prompts, None)
    hosts = {_key(t.speaker) for t in turns[:qa_start]} if qa_start is not None else set()
    for turn in turns:
        name = _key(turn.speaker)
        if _MODERATOR.match(turn.speaker):
            turn.role = "moderator"
        elif name in _ANONYMOUS_ANALYST:
            turn.role = "analyst"
        elif name in hosts or f" {name} " in listed:
            turn.role = "management"
        elif qa_start is not None:
            turn.role = "analyst"
    return Call(turns, qa_start)


def _key_text(text: str) -> str:
    return " ".join(re.sub(r"[^a-z ]", " ", text.lower().replace("\n", " ")).split())
