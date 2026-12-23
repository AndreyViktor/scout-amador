# /add-feature [name]

1. **Plan.** Use the `architect` agent. Stop and wait for a yes.
2. **Contract.** Schemas in `core/schemas.py`, settings in `core/config.py` and `configs/default.yaml`, and their docs in `docs/data-model.md` and `docs/stage-contracts.md`. Stop if the user wants to look at the tables first.
3. **Module.** The logic, importing only `core`, with unit tests.
4. **Stage.** Wire it in `pipeline/dag.py`, with a test of what re-runs.
5. **Try it on a real clip.** `scout run clip01`, and look at the overlay.
6. **Measure.** For a detection or tracking change: `scout bench`, by zone, and save the result in `docs/evidence/`.
7. **Review.** Use the `reviewer` agent, and `security` if it touches footage, credentials or a port. Fix what is critical.
8. `/session-end`

Stop and ask if you meet a pending decision, the scope grows, or the PRD disagrees.
