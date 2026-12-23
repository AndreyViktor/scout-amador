# ADR-010: Mac for development, Colab for training, serverless L4 for production

## Status
Accepted

## Date
2026-12-22

## Context
Training needs an NVIDIA GPU for hours, now and then. Production needs one for under an hour per game. We own neither. Prices: [GPU cost estimates](../evidence/2026-12-gpu-costs.md).

## Decision
- **Mac (MPS):** development and short clips.
- **Colab:** training.
- **Serverless L4 container** running `scout run <game>`: production.

Half precision, batching and TensorRT are tested on the L4. NVIDIA hardware decoding is added only if we measure the GPU waiting for frames.

## Consequences

### Positive
- We pay only for the minutes we use.
- The same command runs everywhere.

### Negative
- Three environments to keep working.
- The L4 cost is an estimate until M1 measures it.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Colab for production | Its terms rule out using it as a backend service. |
| A hosted detection API | About a hundred times the cost of renting the GPU. |
| Buying a GPU | Not worth it before we know the volume. |
