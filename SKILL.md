---
name: jig
description: Lead the work of agents on a software project, from a goal to merged pull requests, and deal with particular kinds of work. Commands refuse what is not ready - work that overlaps, a pull request without a review or tests, a speed-up without numbers, a push while CI runs. Works with any agent, and with nook if it is there. Use it when asked to lead or plan a project, to work through issues or a milestone, to implement an issue with jig or nook, to open a pull request in a repository with a jig.toml, to deal with a flaky test, a failed CI run, a merge conflict, or findings of a review, or when jig or /jig is named. Not for an agent that implements a task of nook (the variable NOOK_TASK_ID is set) - that one runs only `jig step`, `jig ways`, `jig way`, and `jig queue`.
---

# jig

jig leads the work of agents on a repository with a remote on GitHub:

- leading a project from a goal to finished work,
- ways to deal with particular kinds of work,
- the evidence before a pull request opens, and the lessons after it is merged.

It needs no other program than Git and `gh`, and no particular agent. If the project is in nook, nook runs and judges each task, and jig is about what lies around the tasks. `jig next` and all refusals name the commands that fit.

The agent that leads is called the **lead**. That is you, if you read this.

Speed comes from not doing things twice. Understand before you begin, cut the work so that nothing waits for something else, and open a pull request once, when all of its evidence is there.

## Always

1. The program is `bin/jig` in the folder of this file. It is called `jig` below. Run it in the repository, or with `-C DIR`.
2. Read `jig rules` before you begin, and see what counts in the project: `jig goal`. If the person's own instructions say something else, theirs count.
3. Call `jig next` and do what it says, from the top, again and again until only `WAIT` and `PERSON` are left. It works out from the records, Git, nook, and GitHub where each piece of work is. Do not keep that in your head. The playbooks are for what needs judgment.
4. If a command says `NOT ...`, correct the reason and run it again. Do not go around it with `git push`, `git worktree add`, `gh pr create`, or `JIG_BY_HAND`.
5. `NOT ALLOWED` means that a person has to read what the repository brings and run `jig allow`. Ask them to. Do not do it for them.
6. jig gives you no permission that you do not have. What you may push, merge, or publish is up to the person.

## Playbooks

| If you want to | Read |
|---|---|
| Lead a project: plan, cut, order, watch, finish | `playbooks/project.md` |
| Take one issue to a pull request | `playbooks/issue.md` |
| Build one pull request with several agents | `playbooks/split.md` |
| Open a pull request and see it merged | `playbooks/shipping.md` |
| Learn from what had to be done twice | `playbooks/learning.md` |
| Know what to ask, what to decide, and what to report | `playbooks/judgment.md`, or `jig rules` with those of the person |

For a particular kind of work, `jig ways` lists the ways and `jig way NAME` prints one: a flaky test, a failed CI run, a merge conflict, a dependency, data, and more.

## Which command when

| Moment | Command |
|---|---|
| A new repository | `jig init`, then the person runs `jig allow`, then `jig install` |
| At any time | `jig next`, or `jig next TASK` and `jig next DIR` |
| Beginning | `jig goal`, `jig plan FILE`, `jig start` for a task of nook, `jig work` for an agent of your own, with `--issue N` or `--brief FILE` |
| An agent of your own works | nothing: `jig step` leads it. If it asks you what to do, tell it to call that |
| An agent of your own has ended | `jig take BRANCH MESSAGE`. It runs the open steps itself, so what the agent says does not matter |
| A build, a test suite, or another heavy command, also for your agents | `jig queue -- COMMAND`. `jig queue --list` shows who runs and who waits |
| The kind is `performance` | `jig measure DIR -- COMMAND`, before the pull request |
| While others work | `jig watch` in the background, and `jig conflicts` before you ship |
| The code is there | `jig review DIR FILE` with an answer to each finding, at most two rounds; `jig evidence NAME DIR`, `jig note NAME DIR TEXT`, `jig check DIR` |
| Something small is open after the second round, or CI failed then | correct it, and `jig review DIR FILE` with `corrected:` and `tested by:` |
| The correction is large, or a finding could not be shown | prepare it with `jig decide DIR --suggest round --because WHY`, or `good`, then the person runs `jig decide` and chooses |
| A screen changes, or an old test in work that changes no behavior | the person runs `jig agree`, best before the rest is built |
| Everything is there | `jig ship TASK FILE`, or `jig open DIR BRANCH TITLE FILE` |
| CI failed | `jig way failed-ci`, then once `jig push DIR BRANCH WHY`, or `jig rerun RUN` if the machine was at fault |
| It is merged | `jig merged ISSUE`, or `jig merged BRANCH`, which also removes a worktree of `jig work`; after ten of them `jig rework` and `jig hot` |

With nook, ask nook for what it does itself: `nook status`, `nook task resume`, `nook task fix`, and `nook task recheck`.

`jig ship` approves a task. If you run in `nook lead`, the question that comes before `nook task approve` does not come then, because the command is inside another one. So use `ship` only if the person has asked you to bring the work to a pull request.

What agents are told is added by the commands. Do not copy it: `agent/task.md` for a task of nook, `agent/child.md` for an agent of your own, and `agent/principles.md` for both.
