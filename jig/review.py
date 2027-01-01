"""The findings of a review: an answer to each, at most two rounds, and what goes to the person.

A round belongs to a branch. Only a finding with a reproduction stops a change. After the last round,
small corrections of what is open are recorded without another one."""

import re

from . import choose, effects, evidence
from .patterns import matches, name_matches
from .project import now
from .run import Refused, each

NAME = "review"
ROUNDS = 2
WORD = "NOT NOTED"
# Each answer to a finding, with the line that has to follow it.
ANSWERS = {"real": "shown by", "not real": "because", "later": "written in", "ask": "could do"}
# What closes a finding after the last round.
CLOSED = "corrected"
FOLLOWS = {**ANSWERS, CLOSED: "tested by"}
LINE = re.compile(rf"(looked at|finding|{'|'.join([*FOLLOWS, *FOLLOWS.values()])}):[ \t]*(.*)", re.I)
PLACE = re.compile(r"([^\s:`]+):(\d+)")
WHY = {
    "real": "how to see it: an input, an order of events, or the test that fails without the correction. If you cannot "
    "show it, it is `not real`, or `ask` if it is about safety, lost data, or a secret",
    "not real": "the line that proves it, as FILE:LINE",
    "later": "where it was written down: an issue as #N, an address, or a file",
    "ask": "what could happen, for the person",
    CLOSED: "the test that fails without the correction, or the job of CI that failed",
}


def _entries(text):
    """The lines of the file as lists of key and value, and those that are none. A line that begins with
    a blank goes on with the one before it."""
    found, wrong = [], []
    for n, line in enumerate(text.splitlines(), 1):
        m = LINE.fullmatch(line.strip())
        if found and line[:1] in (" ", "\t") and line.strip():
            found[-1][1] += " " + line.strip()
        elif m:
            found.append([m[1].lower(), m[2].strip()])
        elif line.strip():
            wrong.append(
                f"line {n} is none of `looked at:`, `finding:`, {', '.join(f'`{a}:`' for a in FOLLOWS)}, and what follows them"
            )
    return found, wrong


def parse(text):
    """What was looked at, and the findings with their answers. It refuses with everything that is wrong. Pure."""
    entries, wrong = _entries(text)
    looked, findings, before = "", [], ""
    for key, value in entries:
        if key == "looked at":
            looked = f"{looked} {value}".strip()
        elif key == "finding" or key in FOLLOWS:
            findings.append({"answer": key, "title": value, "why": ""})
        elif FOLLOWS.get(before) == key:
            findings[-1]["why"] = value
        else:
            wrong.append(f"`{key}: {value[:60]}` does not follow a finding of its kind")
        before = key
    if len(looked.split()) < 4:
        wrong.append("`looked at:` has to say what was reviewed, and by whom")
    # A finding and its correction have the same title.
    names = [(f["answer"] == CLOSED, f["title"].lower()) for f in findings]
    for f in findings:
        if not f["title"] or names.count((f["answer"] == CLOSED, f["title"].lower())) > 1:
            wrong.append(f"`{f['answer']}: {f['title']}` needs a title of its own")
        if f["answer"] == "finding":
            wrong.append(f"{f['title']}: it has no answer: {', '.join(ANSWERS)}")
        elif not _answered(f):
            wrong.append(
                f"{f['title']}: after `{f['answer']}:` comes `{FOLLOWS[f['answer']]}:` with {WHY[f['answer']]}"
            )
    if wrong:
        raise Refused("\n".join(f"{WORD}: {w}" for w in wrong))
    return looked, findings


def _answered(f):
    if f["answer"] == "not real":
        return PLACE.search(f["why"])
    if f["answer"] == "later":
        return re.search(r"#\d+|https?://\S+|\S+\.\w+", f["why"])
    return len(f["why"]) >= (5 if f["answer"] == CLOSED else 10)


def _places(folder, findings):
    """What is wrong with the lines that are to prove that a finding is not real."""
    wrong = []
    for f in findings:
        if f["answer"] != "not real":
            continue
        for name, line in PLACE.findall(f["why"]):
            file = folder / name
            if file.is_file() and 0 < int(line) <= len(file.read_text(errors="replace").splitlines()):
                break
        else:
            wrong.append(f"{WORD}: {f['title']}: {f['why'][:120]} names no line that is there")
    return wrong


def open_questions(record):
    """The findings that wait for the person: the last answer to each is `ask`, and they have not decided. Pure."""
    last = {f["title"].lower(): f for r in record["rounds"] for part in (r, *r["closings"]) for f in part["findings"]}
    decided = [x for d in record["decisions"] for x in d["asked"]]
    return [f for f in last.values() if f["answer"] == "ask" and [f["title"], f["why"]] not in decided]


def _record(project, branch):
    return project.state.get("reviews", branch, {"rounds": [], "decisions": []})


def questions(project, branch):
    return [f"{f['title']}: {f['why']}" for f in open_questions(_record(project, branch))]


def _allowed(record):
    return ROUNDS + sum(d["what"] == "round" for d in record["decisions"])


def _same(git, last):
    """Whether the change is still the one of the last round: the same patch, or only merges since."""
    if last["patch"] and last["patch"] == git.patch_id():
        return True
    if not git.exists(last["commit"]) or not git.ancestor(last["commit"], "HEAD"):
        return False
    return not git.out("rev-list", "--no-merges", f"{last['commit']}..HEAD", "--not", git.upstream)


def _kind(project):
    kind = evidence.kind(project, NAME)
    if kind.command:
        raise Refused(f"{WORD}: {NAME} has a command here, and only its result counts: jig evidence {NAME} DIR")
    return kind


def found_real(project, git):
    """Whether the last round found something real, and the change is still the one of that round."""
    rounds = _record(project, git.branch())["rounds"]
    if not rounds or rounds[-1]["closings"] or not _same(git, rounds[-1]):
        return False
    return any(f["answer"] == "real" for f in rounds[-1]["findings"])


def how(project, git):
    """What to do if the change has no review yet."""
    record = _record(project, git.branch())
    rounds = record["rounds"]
    if rounds and _same(git, _latest(rounds[-1])):
        if found_real(project, git):
            return "the last round found something real: correct it first"
        return "jig review DIR FILE, which is no new round, because only the base was merged in"
    if len(rounds) >= _allowed(record):
        return _enough(len(rounds))
    return f"jig review DIR FILE, round {len(rounds) + 1} of {_allowed(record)}"


def _enough(n):
    return (
        f"it had {n} rounds, and there is no other one. If a few lines correct what is open or what CI found, say so with "
        "`corrected:` and `tested by:` in FILE: jig way review-findings. Otherwise the change is the fault: make it "
        "simpler, or cut it and begin the smaller part on a new branch. Or a person decides. Prepare that with "
        "`jig decide DIR --suggest round --because WHY`, or `good` instead of `round`, and ask them to run: jig decide"
    )


def _latest(last):
    """The last thing on record about a change: the round, or what was closed after it."""
    return last["closings"][-1] if last["closings"] else last


def _is_test(project, git, text, changed):
    """Whether a text names a test that is there: `NAME`, `a::b::NAME`, or `FILE NAME`. The name has to be
    in a file of tests, or in one that changed since, because a test can be beside the code."""
    name = text.replace("`", "").strip()
    file, _, rest = name.partition(" ")
    only = {file} if rest and (git.folder / file).is_file() else None
    name = re.split(r"::|#", rest if only else name)[-1].strip()
    # One plain word is in every text, and names no test.
    if len(name) < 5 or name.isalpha() and name.islower():
        return False
    there = git.containing(name)
    return any(f in changed or matches(f, project.settings.tests) for f in (there & only if only else there))


def _ci_failures(project, git, since):
    """The jobs that failed for the commit that was looked at last, or for a later one here."""
    later = git.out("rev-list", "--first-parent", f"{since}..HEAD").split()
    failed = {n for c in [since, *later] for n in project.github.failed_at(c)}
    return sorted(n for n in failed if not name_matches(n, project.settings.ci_ignore))


def _lines_since(project, git, last):
    """The lines that changed in each file since a round, and how many of them are outside of tests."""
    lines = git.lines_since(last["commit"])
    return lines, sum(n for f, n in lines.items() if not matches(f, project.settings.tests))


def _reals(last):
    """The real findings of a round that nothing on record has closed. Pure."""
    done = {f["title"].lower() for c in last["closings"] for f in c["findings"] if f["answer"] == CLOSED}
    return [f for f in last["findings"] if f["answer"] == "real" and f["title"].lower() not in done]


def _close(project, git, last, findings):
    """What is wrong with corrections after the last round. They are no round, so they have to be small,
    and each one has to close something."""
    if not git.exists(last["commit"]) or not git.ancestor(last["commit"], "HEAD"):
        return [f"the commit {last['commit'][:8]} of the last round is not below this one"]
    wrong, failed = [], None
    open_ = {f["title"].lower(): f["title"] for f in _reals(last)}
    open_ |= {f["title"].lower(): f["title"] for f in findings if f["answer"] == "real"}
    closes = [f for f in findings if f["answer"] == CLOSED]
    for f in findings:
        if f["answer"] in ("not real", "later"):
            wrong.append(
                f"{f['title']}: only `corrected:`, `real:` with its correction, and `ask:` count here, so leave this out"
            )
    named = {f["title"].lower() for f in closes}
    wrong += [
        f"{title}: it is real, and nothing says that it is corrected"
        for key, title in open_.items()
        if key not in named
    ]
    lines, count = _lines_since(project, git, last)
    for f in closes:
        if _is_test(project, git, f["why"], lines):
            if f["title"].lower() in open_:
                continue
        elif f["title"].lower() in open_:
            wrong.append(f"{f['title']}: no file of tests, and none that changed since, has the test {f['why']}")
            continue
        failed = _ci_failures(project, git, _latest(last)["commit"]) if failed is None else failed
        if not failed:
            wrong.append(
                f"{f['title']}: no open finding has this title, and GitHub knows of no failed run for what was reviewed"
            )
        elif not any(n.lower() in f["why"].lower() for n in failed) and not _is_test(project, git, f["why"], lines):
            wrong.append(
                f"{f['title']}: `tested by:` names no test that is there, and none of the jobs that failed: {', '.join(failed[:5])}"
            )
    if not closes and not (last["closings"] and _same(git, last["closings"][-1])):
        wrong.append("the change is another one since the last round, and nothing says what was corrected")
    most = project.settings.correction_lines
    if count > most:
        wrong.append(f"{count} lines outside of tests changed since the last round, and {most} may")
    return wrong


def review(project, folder, file):
    """Records one round: what was looked at, and an answer to each finding. After the last round, it
    records only what closes the findings that are open."""
    kind, git = _kind(project), project.at(folder)
    evidence.committed(git)
    branch = git.branch()
    if not branch:
        raise Refused(f"{WORD}: no branch is checked out, and a review belongs to one")
    looked, findings = parse(file.read_text())
    wrong = _places(git.folder, findings)
    record = _record(project, branch)
    rounds = record["rounds"]
    again = bool(rounds) and _same(git, rounds[-1])
    closing = not again and len(rounds) >= _allowed(record)
    if any(f["answer"] == CLOSED for f in findings) and not closing:
        wrong.append(
            f"{WORD}: `corrected:` is only for after the last round. Before that, the next round looks at the corrections"
        )
    if again:
        names = {f["title"].lower() for f in findings}
        gone = [f["title"] for f in rounds[-1]["findings"] if f["title"].lower() not in names]
        wrong += [f"{WORD}: {t}: it was found in this round, and now it has no answer" for t in gone]
    if wrong:
        raise Refused("\n".join(wrong))
    # It was about the change as it was before this.
    record.pop("suggestion", None)
    this = {"when": now(), "commit": git.head(), "patch": git.patch_id(), "looked": looked, "findings": findings}
    text = _add_closing(project, git, record, this) if closing else _add_round(project, git, record, this, again)
    if text:
        evidence.record(project, git, NAME, kind.belongs_to, f"{text}. {looked}"[:300])
    else:
        evidence.forget(project, git, NAME, kind.belongs_to)
    tell(project, branch)


def _add_closing(project, git, record, this):
    """Keeps what closes the open findings after the last round, and returns what the evidence says then."""
    rounds, findings = record["rounds"], this["findings"]
    wrong = [f"{WORD}: {w}" for w in _close(project, git, rounds[-1], findings)]
    if wrong:
        raise Refused("\n".join([*wrong, f"{WORD}: {_enough(len(rounds))}"]))
    rounds[-1]["closings"].append(this)
    project.state.put("reviews", git.branch(), record)
    if any(f["answer"] == "real" for f in findings):
        effects.note(project, git, "evidence", NAME)
    titles = ", ".join(f["title"] for f in findings if f["answer"] == CLOSED) or "nothing new"
    return f"after round {len(rounds)}, corrected: {titles}"


def _add_round(project, git, record, this, again):
    """Keeps a round, or a round that is given again, and returns what the evidence says then. That is nothing
    while something real is open."""
    rounds = record["rounds"]
    this["closings"] = rounds[-1]["closings"] if again else []
    record["rounds"] = [*(rounds[:-1] if again else rounds), this]
    project.state.put("reviews", git.branch(), record)
    count = {a: sum(f["answer"] == a for f in this["findings"]) for a in ANSWERS}
    said = ", ".join(f"{n} {a}" for a, n in count.items() if n) or "nothing found"
    n = len(record["rounds"])
    print(f"round {n} of {_allowed(record)}: {said}")
    if not count["real"]:
        return f"round {n}: {said}"
    effects.note(project, git, "evidence", NAME)
    if n < _allowed(record):
        print(
            "Correct what is real, each with a test that fails without it. Then the next round looks at the corrections only"
        )
    else:
        print(f"What is real still stops the change, and {_enough(n)}")
    return None


def tell(project, branch):
    """Says which findings the person has to know of. Returns whether there are any."""
    waiting = questions(project, branch)
    for text in waiting:
        print(f"FOR THE PERSON, because nobody could show whether it is true: {text}")
    if waiting:
        print(
            "It does not merge by itself until they have decided: jig decide. Do not write it where others can read it"
        )
    return bool(waiting)


# How long the reason of a suggestion can be, so that a person reads it at a glance.
GLANCE = 300
# What a person can decide about a change.
WHAT = {
    "round": "one more round of review",
    "good": "good enough as it is now",
}
# What each of them leads to.
LEADS = {
    "round": "the lead has the change looked at again",
    "good": "it goes on towards the merge, without another review and with what is open",
}


def suggestion(project, git):
    """What the lead suggests to the person about the change as it is now, or None."""
    found = _record(project, git.branch()).get("suggestion")
    return found if found and _same(git, found) else None


def suggest(project, folder, what, because):
    """Keeps what the lead suggests, for the person to see. It decides nothing."""
    git = project.at(folder)
    record = _reviewed(project, git, "NOT SUGGESTED")
    because = choose.plain(because)
    if not because or len(because) > GLANCE:
        raise Refused(
            f"NOT SUGGESTED: `--because` needs your reason for the person, in at most {GLANCE} characters. This has {len(because)}"
        )
    record["suggestion"] = {
        "when": now(),
        "what": what,
        "why": because,
        "commit": git.head(),
        "patch": git.patch_id(),
    }
    project.state.put("reviews", git.branch(), record)
    print(f"noted for the person, and nothing is decided. You suggest {WHAT[what]}. Ask them to run: jig decide")


def _reviewed(project, git, word):
    """What is on record for a change about which somebody can decide."""
    branch = git.branch()
    _kind(project)
    record = _record(project, branch)
    if not record["rounds"]:
        raise Refused(
            f"{word}: nobody has reviewed {branch or 'this'} yet, and nothing here takes the place of a review"
        )
    evidence.committed(git)
    return record


def _to_decide(project):
    """The changes that wait for the person, as `evidence.one_of` wants them. Those that only had all of their
    rounds count if there is nothing else, because the lead can still correct something small in them."""
    kind = _kind(project)

    def look(git):
        record = _record(project, git.branch())
        if open_questions(record) or suggestion(project, git):
            return 2
        used_up = record["rounds"] and len(record["rounds"]) >= _allowed(record) and git.clean()
        return 1 if used_up and not evidence.verdict(project, git, NAME, kind.belongs_to) else 0

    found = each(look, evidence.open_work(project))
    most = max((n for _, n in found), default=0)
    return [(evidence.about(git), git.folder) for git, n in found if n == most > 0]


def _facts(project, git, record):
    """What jig knows that speaks for a look by the person, as short texts."""
    last, asked, real = record["rounds"][-1], open_questions(record), _reals(record["rounds"][-1])
    found = [f"it had {len(record['rounds'])} of {_allowed(record)} rounds"]
    if real:
        found.append(f"real findings without a correction on record: {len(real)}")
    if asked:
        found.append(f"findings about safety, lost data, or a secret that nobody could show: {len(asked)}")
    if not git.exists(last["commit"]) or not git.ancestor(last["commit"], "HEAD"):
        found.append("the commit of the last round is not below this one")
    elif count := _lines_since(project, git, last)[1]:
        most = project.settings.correction_lines
        found.append(
            f"{count} lines outside of tests changed since the last round"
            + (f", and {most} may" if count > most else "")
        )
    return found


def _show(findings):
    for f in findings:
        print(f"  {f['answer']}: {choose.plain(f['title'])}\n    {FOLLOWS[f['answer']]}: {choose.plain(f['why'])}")


def _show_all(record):
    """Everything on record about the reviews of a change."""
    for n, r in enumerate(record["rounds"], 1):
        print(f"\nround {n}, {r['when']}, at {r['commit'][:8]}: {choose.plain(r['looked'])}")
        _show([f for part in (r, *r["closings"]) for f in part["findings"]])
    for d in record["decisions"]:
        print(f"\ndecided by a person, {d['when']}: {WHAT[d['what']]}\n    because: {choose.plain(d['why'])}")


def _choose(record, offer, facts):
    """What the person decides, and why, or None. Nothing but a choice of theirs counts."""
    start = list(WHAT).index(offer["what"]) if offer else 3
    both = [f"{text[0].upper()}{text[1:]}: {LEADS[what]}" for what, text in WHAT.items()]
    choices = [c + " (suggested)" if offer and n == start else c for n, c in enumerate(both)]
    rest = ("Show everything, and ask again", "Change nothing", "Decide with a reason in your own words")
    while True:
        at = choose.pick("What do you want?", [*choices, *rest], start)
        if at is None or at == 3:
            return None
        if at < 2:
            what = list(WHAT)[at]
            return what, offer["why"] if offer and offer["what"] == what else f"they knew this: {'; '.join(facts)}"
        if at == 2:
            _show_all(record)
        elif why := choose.line("Your reason, in any language: "):
            at = choose.pick(f"Because: {why}. What do you want?", [*both, "Change nothing"], 2)
            return (list(WHAT)[at], why) if at in (0, 1) else None


def decide(project, folder=None):
    """Lets the person decide about a change whose rounds are used up, or about a finding that nobody
    could show. It needs a terminal, so that an agent does not decide by itself. Without a folder, it is about
    what waits."""
    no_person = "NOT DECIDED: only a person can, in a terminal: jig decide"
    if folder is None:
        choose.person(no_person)
        folder = evidence.one_of(
            _to_decide(project), "NOT DECIDED: nothing waits for you. For another change: jig decide DIR"
        )
    git = project.at(folder)
    record, kind = _reviewed(project, git, "NOT DECIDED"), _kind(project)
    choose.person(no_person)
    last, tip, offer = _latest(record["rounds"][-1]), git.head(), suggestion(project, git)
    facts, still = _facts(project, git, record), [*_reals(record["rounds"][-1]), *open_questions(record)]
    print(f"{evidence.about(git)}\n\nWhat jig knows:")
    for text in facts:
        print(f"  {text}")
    if still:
        print("\nStill open:")
        _show(still)
    if not _same(git, last):
        print(f"\nThe change since then: git -C {choose.plain(str(git.folder))} diff {last['commit'][:8]}")
    if offer:
        print(f"\nThe lead suggests: {WHAT[offer['what']]}\n  Its reason, not checked by jig: {offer['why']}")
    decided = _choose(record, offer, facts)
    if not decided:
        raise Refused("NOT DECIDED: nothing was changed")
    if git.head() != tip or not git.clean() or _record(project, git.branch()) != record:
        raise Refused("NOT DECIDED: the change or its review is another one by now, so look again")
    what, why = decided
    asked = [[f["title"], f["why"]] for f in open_questions(record)] if what == "good" else []
    record["decisions"].append({"when": now(), "what": what, "why": why, "commit": tip, "asked": asked})
    record.pop("suggestion", None)
    project.state.put("reviews", git.branch(), record)
    if what == "good":
        evidence.record(project, git, NAME, kind.belongs_to, f"a person decided: {why}")
    else:
        print(f"one more round, so {_allowed(record)} in all")
