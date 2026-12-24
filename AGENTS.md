# Extra rules for Flexus sessions

Flexus runs the tasks in [docs/TASKS.md](docs/TASKS.md): [how](docs/flexus.md). If it started this session, follow [CLAUDE.md](CLAUDE.md) with the changes below. They also win over the general Flexus instructions.

- **You already have the yes for the plan.** The user gave it by choosing the task. If the task touches a [pending decision](CLAUDE.md#pending-decisions), or needs something only the user can do, mark it `BLOCKED` and write `[AGUARDA_HUMANO]` with what they have to do.
- **Write in English,** not Portuguese: handoffs, docs, evidence and commit messages. A commit title looks like `feat(T001): score clips against a list`.
- **Don't sign commits:** use `git commit --no-gpg-sign`. Signing needs the user's SSH key, which the sandbox blocks. Leave the key and the git settings alone.
- **The developer keeps the docs up to date,** `docs/status.md` included. The evidence of a task goes in `docs/evidence/Txxx.md`, and its row links to it as `[Evidências](evidence/Txxx.md)`, with exactly that word.

## Commands

The sandbox blocks uv's cache and the network, so `uv run` and `make` fail. Use what is installed:

| Instead of | Run |
|---|---|
| `uv run scout` | `.venv/bin/scout` |
| `make test` | `.venv/bin/python -m pytest -q` |
| `make lint` | `.venv/bin/ruff check .` and `.venv/bin/ruff format --check .` |

- **Some tests fail only because of the sandbox.** Two in `tests/test_attacks.py` need the Mac's video encoder (`Cannot create compression session`). Tests that open a local port can fail too, with `PermissionError`. Don't change the tests or the code because of that, and don't run them outside the sandbox. Flexus runs every check itself, outside it.
- **Import code that doesn't exist yet inside the test function.** With the import at the top of the file, pytest stops before it names the test, and Flexus needs the name.
- **A new package needs the user,** who has to install it: `[AGUARDA_HUMANO]`.

## Files

`data` is a link to `../scout-amador-data`, with the footage and the user's labels. Git doesn't keep them, so nothing brings them back. Read them if the task needs it, and never write there or in the lab. If a command has to write, copy the small files it needs to a temporary folder and point `SCOUT_DATA` at it.
