"""The texts for agents: rules, principles, and the ways for particular kinds of work."""

import re
from pathlib import Path

from .run import Refused

ROOT = Path(__file__).resolve().parent.parent
PROGRAM = ROOT / "bin" / "jig"


def text(*parts):
    return ROOT.joinpath(*parts).read_text().strip()


def names():
    return sorted(f.stem for f in (ROOT / "ways").glob("*.md"))


def way(name):
    if name not in names():
        raise Refused(f"there is no way named {name}. There are: {', '.join(names())}")
    return text("ways", f"{name}.md")


def listing():
    """Each way with the line that says when to use it."""
    width = max(map(len, names()))
    return "\n".join(f"{n:{width}}  {''.join(re.findall(r'^When: (.*)$', way(n), re.M))}" for n in names())


def for_task(kind, has_steps=False):
    """What a task of nook is told about the way to work. If a program judges the steps, it also names them."""
    if has_steps:
        return f"This is a task of the kind `{kind}`. `{PROGRAM} step` names each step of it.\n"
    return f"This is a task of the kind `{kind}`. Work in this way.\n\n{way(kind)}\n"


def kickoff(folder, touches, kind, brief, instructions="", has_steps=False):
    """The whole text for an agent that the lead starts itself."""
    parts = [
        f"# Rules\n\n{text('agent', 'child.md').replace('JIG', str(PROGRAM))}",
        f"# Principles\n\n{text('agent', 'principles.md')}",
    ]
    if instructions:
        parts.append(f"# This project\n\n{instructions}")
    if not has_steps:
        parts.append(f"# The way to work\n\n{way(kind)}")
    parts += [
        f"# Where\n\nWorktree: {folder}\nPaths that you may change:\n" + "\n".join(f"- {p}" for p in touches),
        f"# Job\n\n{brief.strip()}",
    ]
    return "\n\n".join(parts) + "\n"


def guide(person):
    """Everything that a lead has to know, for an agent that cannot load a skill."""
    skill = re.sub(r"\A---.*?\n---\s*", "", text("SKILL.md"), flags=re.S)
    books = [text("playbooks", f.name) for f in sorted((ROOT / "playbooks").glob("*.md")) if f.stem != "judgment"]
    return "\n\n".join([skill, *books, judgment(person)])


def judgment(person):
    """The rules that no command can check, with those of the person."""
    parts = [text("playbooks", "judgment.md"), f"Talk with the person in this language: {person.language}."]
    if person.rules:
        file = Path(person.rules).expanduser()
        if not file.is_file():
            raise Refused(f"config.toml: `rules` names {file}, which is not there")
        parts.append(file.read_text().strip())
    return "\n\n".join(parts)
