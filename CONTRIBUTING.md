# Contributing to jig

## Where things are

| | |
|---|---|
| `jig/cli.py` | the commands with their arguments and help texts, grouped as in `parser` |
| `jig/project.py`, `settings.py` | what jig knows about a project and how it reads `jig.toml` |
| `jig/git.py`, `github.py`, `nook.py`, `run.py` | the only places that start other programs |
| `jig/choose.py` | the only place where a person answers |
| the other files in `jig/` | one per command or group of commands |
| `agent/`, `ways/`, `playbooks/`, `templates/` | the texts that agents and people get as files |
| `examples/` | example settings |

Commands spend most of their time waiting for GitHub and Git. Independent questions are therefore asked at the same time, with `together` and `each` in `run.py`, and answers are passed along instead of asked for again. Changes always happen one at a time, in order.

## Before a pull request

The style rules are in `ruff.toml`.

```sh
jig test
uvx ruff check && uvx ruff format --check
uvx pyright jig bin
```

`jig test` runs every test in its own process, eight at a time. It takes one to two minutes on an otherwise idle computer.

## The tests

`test_without_nook.py` takes an issue all the way through without nook. `test_steps.py` goes through the steps of `jig step` with real tests. The `test_orders_*.py` files run the real code and try every order in which things can happen:

- Someone else starts on the same file before each step of `work`, `claim`, and `start`. Only one of the two gets the file.
- Someone commits before each step of `open` and `push`. Only what was checked gets pushed.
- The things a pull request needs arrive and go stale in every order. `check` says `ready` only when they are all there and up to date.
- `work`, `start`, and `open` are stopped before each change they make. Running the same command again continues from there or says how to.
- From every state that a piece of work can be in, `jig next` leads to a merge.

If you add a command or a state, add it to one of these. `test_choose.py` presses real keys in a terminal of its own. In the other tests, `person` in `world.py` chooses.

The tests work in temporary folders with a fake `gh` and a fake `nook`, so you don't need nook to run them.

Everything jig uses from nook by name, such as commands and JSON fields, is listed in `jig/nook.py`. To check that list against a new version of nook, run `python3 tests/nook_source.py DIR` with the folder of its source.
