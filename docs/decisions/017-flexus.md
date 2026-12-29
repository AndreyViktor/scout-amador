# ADR-017: Flexus does the coding tasks

## Status
Accepted

## Date
2026-12-24

## Context
[TASKS.md](../TASKS.md) has dozens of tasks, each sized for one Claude session. The user no longer wants to write code or review it by hand. Flexus, the user's own runner, does a task with separate sessions that plan, test, code and review, and runs our checks between them.

It works unattended, in the folder it is given. That folder also held the footage and the user's labels, which git doesn't keep.

## Decision
- Flexus does the coding tasks in this repo, on `main`.
- Footage, labels and results move to `../scout-amador-data`. `data` is a link to it. The sandbox lets a session's commands read that folder and not write to it.
- Every role uses Claude Code. Our [privacy rules](../risks-and-hypotheses.md#privacy) allow footage to go to Claude and to no other model.
- Pending decisions still stop a task and wait for the user.
- Its sessions don't sign their commits, so they never need the user's SSH key.

How to use it: [flexus.md](../flexus.md).

## Consequences

### Positive
- By default, a change comes with a test that failed first, and a review by a session that didn't write it.
- Unattended commands can't damage the footage or the labels.

### Negative
- No person reads a change before it is on `main`. Undoing one takes a `git revert`.
- Nobody can edit this folder during a run.
- A task takes at least four sessions of the Claude subscription.
- `flexus.yaml` names only the oldest Flexus version accepted, so a promoted version reaches this project without a commit here.
- Tasks that write to `data/` need a normal session.
- Two tests can't run inside a session, because its sandbox blocks the Mac's video encoder. Allowing it would weaken the network block. Flexus's own checks still run them.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Flexus in its own clone, merged by hand | The user doesn't want to review by hand, and it is one more folder to keep up to date. |
| Data inside this folder | Unattended sessions could change files that git can't bring back. |
| Codex for some roles | Footage could reach a model that our privacy rules don't allow. |
