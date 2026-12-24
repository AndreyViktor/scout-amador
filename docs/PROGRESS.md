# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T203: the offline path search

**Goal:** a function that turns the filtered ball candidates of a whole game into a `ball` table, by choosing one path over all of them. It fills short gaps, and says "unavailable" in long ones and where no path is worth it. The `ball` stage doesn't use it yet: that is T204. The full plan is in [the handoff](handoffs/T203/1-technical_planner.json).

**Steps**
1. A failing test where a steady, weak ball beats stronger candidates that jump around.
2. `best_path` in a new `tracking/ball_path.py`: the lab's rule in seconds and frame heights, vectorised with NumPy, and able to stop and start again.
3. Its settings in a new section, `ball_path`. No stage reads it, so no saved run is redone.
4. A test that compares it with a plain loop of the same rule.
5. Score it on clip01's saved candidates, then the docs and `docs/evidence/T203.md`.

**Checks:** diff-check, lint, format, test. No session writes in `data/`.

**State:** the RED is written. `tests/test_ball_path.py::test_a_steady_weak_ball_beats_stronger_candidates_that_jump` fails with `ModuleNotFoundError: No module named 'scout_amador.tracking.ball_path'`. Next is the developer's implementation, which must also add the tests for C2 and C3.

**Blockers:** none.
