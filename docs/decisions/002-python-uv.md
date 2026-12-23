# ADR-002: Python 3.12 for the whole engine, with uv and a lockfile

## Status
Accepted

## Date
2026-12-22

## Context
Detection takes almost all of the run time, and it already runs in C, C++ or GPU code. See [the speed measurements](../evidence/2026-12-mac-speed.md).

## Decision
The engine is Python 3.12. Dependencies are managed with uv and locked in `uv.lock`, for macOS on Apple silicon and Linux on x86-64. `rfdetr` is pinned to the version the lab benchmark used.

The label tool's page is browser JavaScript, and a future app may use TypeScript.

## Consequences

### Positive
- One language from training to production.
- The same package versions everywhere.

### Negative
- The Mac and CUDA need different PyTorch builds, so small numeric differences between them are expected.
- Changing `rfdetr` means running the parity benchmark again.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Rust or C++ for everything around the detector | The measurements show little to gain. |
| pip and requirements.txt | No lockfile. The lab's file didn't even list `rfdetr`. |
