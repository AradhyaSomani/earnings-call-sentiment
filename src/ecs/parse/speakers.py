"""Split transcript text into speaker turns, find the start of Q&A, and assign roles."""

import re
from collections import Counter
from dataclasses import dataclass
from difflib import get_close_matches

from ecs.parse.parts import analyst_call

# "Moderator:", "Salil Parekh:", "Mr. A. B. Rao – CFO:", "Ankur Rudra, JP Morgan:"
_TITLE = r"(?:(?:Mr|Ms|Mrs|Dr)\.?\s+)?"
_WORD = r"(?:[A-Z][\w.'’&-]*|&|of|and|the|\([A-Z][^)]*\))"
LABEL = re.compile(
    rf"^(?P<label>{_TITLE}{_WORD}(?:[ ,–-]+{_WORD}){{0,13}})\s*:(?:\s+(?P<rest>.*))?$"
)
_MODERATOR = re.compile(r"\b(moderator|operator)\b|^host$", re.I)
_ANONYMOUS_ANALYST = {
    "participant",
    "questioner",
    "analyst",
    "unidentified analyst",
    "unidentified participant",
}
# "On Costs: ..." is a heading inside a speech.
_HEADING = re.compile(r"^(on|in|for|the|our|and|but|so|now|coming|moving|key|as|to|with)\b", re.I)
_NOT_SPEAKERS = {"note", "disclaimer", "date", "subject", "sub", "ref", "time", "management"}
_DISCLAIMERS = {"disclaimer", "safe harbor", "safe harbour"}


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
_EXECUTIVE = re.compile(
    r"\b(officer|director|president|head|chair(man|person)|manager|secretary|relations"
    r"|c[efot]o|cmd|md)\b",
    re.I,
)
_TITLED = re.compile(r"^(Mr|Ms|Mrs|Dr|Shri|Smt|Sh)\b\.?\s")
_TIME = r"\d{1,2}[:.]\d\d(?:[:.]\d\d)?"
_TIMED = re.compile(rf"^(\S.*?)\s*(?:\({_TIME}\)\s*:|{_TIME}\s*[–-]\s*{_TIME}(?:\s*\(.*\))?)$")
_QA_TIMED = re.compile(rf"^(q ?& ?a session)\s*\({_TIME}\s*[–-]\s*{_TIME}\)$", re.I)
_SPEAKER_IN_BRACKETS = re.compile(r"^(?:Questioner|Company Speaker)\s*\((.+?)\)?\s*:?$")
_BROKER = re.compile(
    r"\b(securities|broking|brokers?|research|equities|stock|capital markets|lilladher)\b", re.I
)
_HAND_BACK = re.compile(r"\bclosing (comment|remark)|\bhand (the )?(call|conference|over)", re.I)
_GREETING = re.compile(r"\bwelcome\b", re.I)
LONG_SPEECH = 400  # words
# How people introduce their own question; executives say "your question".
_ASKING = re.compile(
    r"\bmy (\w+ )?questions?\b|\bquestions? from my side|\bcongrat(s|ulations) on\b"
    r"|\b(have|had|got) (just )?(a|one|two|three|couple of|a few) (\w+ )?questions?\b",
    re.I,
)
_CLOSING = re.compile(r"\bconclude|\bdisconnect\b", re.I)
_ANALYST_LIST = re.compile(
    r"^\W*(analysts?|((conference|corporate) call|external|q ?& ?a) participants)\b", re.I | re.M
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
    listed: frozenset[str] = frozenset()  # names on the company's participant list
    unread: int = 0  # words before the first turn; many mean the opening was not understood


def name_key(name: str) -> str:
    """Name without title, firm or punctuation, for matching."""
    name = re.split(r"\s+[–-]\s+|,", name)[0]
    name = re.sub(r"\b(mr|ms|mrs|dr|shri|smt|sh)\b\.?", " ", name, flags=re.I)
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
    # Analysts can have a list of their own, just after the company's (ONGC, some Adani calls).
    start = heads[-1]
    if len(heads) > 1 and re.match(r"q ?& ?a", lines[start], re.I):
        start = heads[-2]
    listed = f" {_key_text(' '.join(lines[start:first]))} "

    def is_name(line: str) -> bool:
        if line.lower() in ("moderator", "operator"):
            return True
        if re.search(r"[a-z]{3}\.$", line):  # the end of a sentence that names someone
            return False
        words = name_key(line).split()
        return (
            1 < len(words) < 6
            and f" {' '.join(words)} " in listed
            and bool(LABEL.match(f"{line}:"))
        )

    body = [f"{ln}:" if is_name(ln) else ln for ln in lines[first:]]
    return "\n".join(lines[start:first] + body)


def _openers(text: str) -> set[str]:
    """Labels that can start the call: the moderator's, and anyone who speaks both before and
    after the first moderator label. Without a moderator: anyone who speaks twice, or whose
    titled name ('Sh V Srikanth') is also printed elsewhere, such as in the participant list."""
    matches = [m for ln in text.splitlines() if (m := LABEL.match(ln.strip()))]
    labels = [m["label"] for m in matches if not (m["rest"] or "").isupper()]
    moderators = {label for label in labels if _MODERATOR.search(label)}
    first = next((i for i, label in enumerate(labels) if label in moderators), None)
    if first is not None:
        return moderators | {x for x in labels[:first] if x in labels[first:] and " " in x}
    return {
        label
        for label, n in Counter(labels).items()
        if " " in label and (n > 1 or _TITLED.match(label) and text.count(label) > 1)
    }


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
    listed = {name_key(ln) for ln in lines[:first] if LABEL.match(f"{ln}:")}
    speakers |= {ln for ln in names if name_key(ln) in listed}
    return "\n".join(lines[:first] + [f"{ln}:" if ln in speakers else ln for ln in lines[first:]])


def _tidy_labels(text: str) -> str:
    """Drop time stamps from labels (Jio Financial, Reliance) and use one kind of dash."""
    out = []
    for line in map(str.strip, text.splitlines()):
        if re.match(r"^[A-Z][\w.]*( [A-Z][\w.]*){1,3} — \S.{,90}$", line):
            line = line.replace("—", "–")
        if (m := _TIMED.match(line)) and LABEL.match(f"{m[1]}:"):
            line = f"{m[1]}:"
        elif m := _SPEAKER_IN_BRACKETS.match(line):
            line = f"{m[1]}:"
        elif m := _QA_TIMED.match(line):
            line = m[1]
        out.append(line)
    return "\n".join(out)


def _label_participants(text: str) -> str:
    """Add the colon to 'Amit Rao, Axis Capital' lines (Tata Steel) that repeat a line of the
    participant list printed above the call."""
    lines = text.splitlines()
    first = next(
        (i for i, ln in enumerate(lines) if re.match(r"(operator|moderator):", ln, re.I)), 0
    )
    heads = [i for i, ln in enumerate(lines[:first]) if re.search(r"participants:?$", ln, re.I)]
    if not heads:
        return text
    listed = {ln for ln in lines[heads[0] + 1 : first] if "," in ln and LABEL.match(f"{ln}:")}
    return "\n".join(lines[:first] + [f"{ln}:" if ln in listed else ln for ln in lines[first:]])


def _label_titled_lines(text: str) -> str:
    """Handle meetings without a moderator (SBI, Siemens), where a bullet often precedes both
    the label, 'Mr. A. Rao – Chairman, Example', and the speech."""
    lines = text.splitlines()
    if any(re.match(r"\W*(moderator|operator)\s*:", ln, re.I) for ln in lines):
        return text
    bare = [_BULLET.sub("", ln).strip() for ln in lines]
    for i, (line, tail) in enumerate(zip(bare, bare[1:], strict=False)):
        wrapped = _TITLED.match(line) and " - " in line.replace("–", "-") and line[-1] != ":"
        if wrapped and tail.endswith(":") and len(tail) < 40 and LABEL.match(f"{line} {tail}"):
            bare[i], bare[i + 1] = f"{line} {tail}", ""
    is_label = [
        bool(
            _TITLED.match(ln)
            and re.search(r":$|\s[–-]\s", ln)
            and LABEL.match(f"{ln.rstrip(' :')}:")
        )
        for ln in bare
    ]
    counts = Counter(ln for ln, label in zip(bare, is_label, strict=True) if label)
    if sum(n for n in counts.values() if n > 1) < 10:
        return text
    first = next(i for i, ln in enumerate(bare) if is_label[i] and counts[ln] > 1)
    body = [
        f"{ln.rstrip(' :')}:" if label else ln
        for ln, label in zip(bare[first:], is_label[first:], strict=True)
    ]
    return "\n".join(lines[:first] + body)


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
        # "Management:" heads a list on the cover, but some calls also use it as a speaker.
        if label and label.lower() in _DISCLAIMERS and turns and _CLOSING.search(turns[-1].text):
            break
        if (
            label
            and label.lower() in _NOT_SPEAKERS | _DISCLAIMERS
            and not (turns and label == "Management")
        ):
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


def _restore_colons(text: str) -> str:
    """Add the colon a transcriber left out: 'Moderator The next question is ...'.

    Only for the moderator and speakers labelled with a colon at least twice, and only where a
    sentence can start or where the label has the line to itself.
    """
    lines = [ln.strip() for ln in text.splitlines()]
    labels = Counter(m["label"] for ln in lines if (m := LABEL.match(ln)))
    known = [x for x, n in labels.items() if _MODERATOR.search(x) or (n > 1 and " " in x)]
    if not any(_MODERATOR.search(label) for label in known):
        return text
    names = "|".join(re.escape(x) for x in sorted(known, key=len, reverse=True))
    bare = re.compile(rf"^({names}) (?=[A-Z][\w'’,.]* )")
    openings = (i for i, ln in enumerate(lines) if re.match(r"(moderator|operator)\s*:", ln, re.I))
    first = next(openings, len(lines))
    for i in range(first + 1, len(lines)):
        if re.search(r"[.?!:\d]$", lines[i - 1]) and not LABEL.match(lines[i]):
            lines[i] = f"{lines[i]}:" if lines[i] in known else bare.sub(r"\1: ", lines[i])
    return "\n".join(lines)


def _normalise_layout(text: str) -> str:
    """Rewrite every known layout as 'Name: text' lines. Each step leaves other layouts alone."""
    text = _label_titled_lines(_tidy_labels(_normalise_bullets(text)))
    text = _label_name_and_firm(_label_participants(_label_standalone_names(text)))
    return _restore_colons(text)


def parse_call(text: str) -> Call:
    """Roles: company speakers are named on the cover or speak before Q&A; the rest are analysts.

    Investor-relations hosts are often missing from the cover, hence the second condition.
    Without a Q&A prompt the two groups can't be told apart, so unlisted speakers stay 'unknown'.
    """
    cover, turns, qa_start = _split(_normalise_layout(analyst_call(text)))
    analysts = _ANALYST_LIST.search(cover)
    listed = f" {_key_text(cover[: analysts.start()] if analysts else cover)} "
    # A company host reads out the prompts when the moderator does not.
    if qa_start is None:
        qa_start = _first_prompt(turns)
    company = _company_firms(turns, listed)
    if qa_start is None and not any(_MODERATOR.search(t.speaker) for t in turns):
        qa_start = _first_outsider(turns, listed, company)
    named_moderator = re.search(r"^moderators?\s*:(.*)$", cover, re.I | re.M)
    moderator_line = f" {_key_text(named_moderator[1])} " if named_moderator else ""
    hosts = {name_key(t.speaker) for t in turns[:qa_start]} if qa_start is not None else set()
    brokers: set[str] = set()
    roles: dict[str, str] = {}
    for i, turn in enumerate(turns):
        name = name_key(turn.speaker)
        asks = i > (qa_start or len(turns)) and _introduced(name, turns[qa_start:i])
        if _MODERATOR.search(turn.speaker):
            turn.role = "moderator"
        elif f" {name} " in moderator_line:
            turn.role = "analyst" if asks else "moderator"
        elif name == "management":
            turn.role = "management"
        elif name in _ANONYMOUS_ANALYST:
            turn.role = "analyst"
        elif name in brokers or (
            i < (qa_start or 0) and _hosted_by_broker(turn.speaker, name, cover)
        ):
            brokers.add(name)
            turn.role = "analyst" if asks else "moderator"
        elif i >= (qa_start or len(turns)) and _role_by_label(turn.speaker, company) == "analyst":
            turn.role = "analyst"
        elif name in hosts or f" {name} " in listed:
            turn.role = "management"
        elif qa_start is not None and (role := _role_by_label(turn.speaker, company)):
            turn.role = roles[name] = role
        elif qa_start is not None:
            turn.role = roles.setdefault(name, _role_in_qa(turns, i, name))
    _settle_spellings(turns)
    names = {name_key(t.speaker) for t in turns}
    return Call(
        turns, qa_start, frozenset(n for n in names if f" {n} " in listed), len(cover.split())
    )


def _first_prompt(turns: list[Turn]) -> int | None:
    """The turn that opens the Q&A, going by its words."""
    prompts = [i for i, t in enumerate(turns) if _QA_PROMPT.search(t.text)]
    by_moderator = [i for i in prompts if _MODERATOR.search(turns[i].speaker)]
    prompts = by_moderator or prompts
    if not prompts:
        return None
    first = prompts[0]
    # An executive who ends a long speech with "now the first question" is still giving remarks.
    if not by_moderator and len(turns[first].text.split()) > LONG_SPEECH:
        return first + 1
    # A greeting may announce the Q&A before the remarks are read. Some calls do start with it.
    if _GREETING.search(turns[first].text) and len(prompts) > 1 and prompts[1] <= first + 8:
        between = turns[first + 1 : prompts[1]]
        if any(len(t.text.split()) > 200 for t in between) or len(between) == 1:
            first = prompts[1]
    return first


def _firm(label: str) -> str:
    """The firm in 'Mr. A. Rao – Chairman, Example Limited'; empty when only a title is given."""
    parts = re.split(r"\s+[–-]\s+|,\s*", label)
    if len(parts) < 2 or _EXECUTIVE.search(parts[-1]):
        return ""
    return re.sub(r" (limited|ltd)$", "", _key_text(parts[-1]))


def _company_firms(turns: list[Turn], listed: str) -> set[str]:
    """How the labels name the company: the firms of participants listed as management, or the
    firm of whoever speaks first when none of them is on the list. Broker hosts don't count."""
    labels = [t.speaker for t in turns]
    speakers = [s for s in labels if not _MODERATOR.search(s) and not _BROKER.search(s)]
    on_list = {_firm(s) for s in speakers if f" {name_key(s)} " in listed} - {""}
    return on_list or {_firm(s) for s in speakers[:1]} - {""}


def _outside(firm: str, company: set[str]) -> bool:
    """'State Bank' and 'State Bank of India' are the same firm."""
    return bool(firm and company) and not any(
        firm.startswith(c) or c.startswith(firm) for c in company
    )


def has_title(label: str) -> bool:
    return bool(_EXECUTIVE.search(label))


def _role_by_label(label: str, company: set[str]) -> str | None:
    """Role from the firm or job title in the label; None when they don't settle it."""
    firm, titled = _firm(label), bool(_EXECUTIVE.search(label))
    if firm and company:
        return "analyst" if _outside(firm, company) else "management"
    if firm:
        return None if titled else "analyst"
    return "management" if titled else None


def _first_outsider(turns: list[Turn], listed: str, company: set[str]) -> int | None:
    """Where Q&A starts in a meeting without a moderator: the first speaker from another firm."""
    for i, turn in enumerate(turns):
        firm, name = _firm(turn.speaker), f" {name_key(turn.speaker)} "
        if i and _outside(firm, company) and name not in listed:
            return i
    return None


def _role_in_qa(turns: list[Turn], i: int, name: str) -> str:
    """Role of someone first heard at turn i of the Q&A who is not on the participant list.

    Moderators introduce analysts, so an analyst is named in the hand-over or is at least the
    next to speak. Executives who join in to answer are neither.
    """
    said = " ".join(t.text for t in turns if name_key(t.speaker) == name)
    if _ASKING.search(said):
        return "analyst"
    moderated = [t for t in turns if _MODERATOR.search(t.speaker)]
    if len(moderated) < 3:
        return "analyst"  # nobody introduces speakers, so there is nothing to go on
    if _introduced(name, moderated):
        return "analyst"
    previous = turns[i - 1]
    if _MODERATOR.search(previous.speaker) and not _HAND_BACK.search(previous.text):
        return "analyst"
    return "management"


def _settle_spellings(turns: list[Turn]) -> None:
    """Give 'Avneesh Roy' and 'Abneesh Roy' one role: analyst if a moderator announces a question
    from either, otherwise the role of the spelling heard more often."""
    count = Counter(name_key(t.speaker) for t in turns)
    role = {name_key(t.speaker): t.role for t in turns}
    names = [n for n, _ in count.most_common() if " " in n]
    for i, name in enumerate(names):
        for other in get_close_matches(name, names[i + 1 :], 3, 0.88):
            if {role[name], role[other]} == {"analyst", "management"}:
                asked = _introduced(name, turns) or _introduced(other, turns)
                role[name] = role[other] = "analyst" if asked else role[name]
                for turn in turns:
                    if name_key(turn.speaker) in (name, other):
                        turn.role = role[name]


def _introduced(name: str, turns: list[Turn]) -> bool:
    """A moderator among these turns announces a question from this person."""
    tokens = {w for w in name.split() if len(w) > 2}
    return any(
        bool(tokens) and tokens <= set(_key_text(m[1]).split())
        for t in turns
        if _MODERATOR.search(t.speaker)
        for m in re.finditer(r"\b(?:question|line of|next is|go to)\b(.{0,120})", t.text, re.I)
    )


def _hosted_by_broker(label: str, name: str, cover: str) -> bool:
    """The label or the speaker's line on the cover names a brokerage."""
    lines = [ln for ln in cover.splitlines() if name and name in _key_text(ln)]
    return any(_BROKER.search(text) for text in [label, *lines])


def _key_text(text: str) -> str:
    return " ".join(re.sub(r"[^a-z ]", " ", text.lower().replace("\n", " ")).split())
