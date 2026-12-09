# Conlang bench results

Written by `python -m utp.eval.bench report`. Method and the model shortlist: `docs/MODEL_EVAL.md`.

## Language models

| Model | Overall | sound | shape | build | reuse | translate | read | batch | sentences | Time |
|---|---|---|---|---|---|---|---|---|---|---|
| Claude Opus 5.5 (control) | **91.1** | 100.0 | 100.0 | 96.2 | 83.3 | 96.2 | 98.0 | 75.0 | 80.0 | - |

## Embedding models: the reverse dictionary

A concept's definition (from the shared concept list) must find its Vulcan word among every gloss.

| Model | Recall@1 | Recall@5 | MRR | Time |
|---|---|---|---|---|
| embed: qwen3-embedding:4b | 43.3 | 83.3 | 0.603 | 189 s |
| embed: nomic-embed-text:latest | 17.5 | 52.5 | 0.342 | 53 s |
| baseline: word overlap (no model) | 8.3 | 11.7 | 0.098 | - |
