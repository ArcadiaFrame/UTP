# Conlang bench results

Written by `python -m utp.eval.bench report`. Method and the model shortlist: `docs/MODEL_EVAL.md`.

## Language models

**Overall** forgives one slip: a Vulcan spelling written where the prompt asks for a dictionary key (`{kaun}` for `{new}`), which `rescore` maps back. **Strict** is the score as answered. Family scores are the forgiving ones.

| Model | Overall | Strict | sound | shape | build | reuse | translate | read | batch | sentences | Time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Claude Opus 5.5 (control) | **91.1** | 91.1 | 100.0 | 100.0 | 96.2 | 83.3 | 96.2 | 98.0 | 75.0 | 80.0 | - |
| gemma4:31b-mlx (thinking) | **84.3** | 80.4 | 90.6 | 93.8 | 87.3 | 75.0 | 77.0 | 92.2 | 68.8 | 90.0 | 98 min |
| gemma4:31b-mlx (no thinking) | **81.0** | 71.7 | 90.6 | 81.2 | 87.5 | 58.3 | 89.7 | 82.8 | 87.5 | 70.0 | 11 min |
| qwen3.8:27b-mlx (thinking) | **80.0** | 68.5 | 75.0 | 87.5 | 82.1 | 50.0 | 75.9 | 95.5 | 93.8 | 80.0 | 68 min |
| qwen3.8:27b-mlx (no thinking) | **71.3** | 54.7 | 46.9 | 62.5 | 61.1 | 66.7 | 77.8 | 95.5 | 100.0 | 60.0 | 14 min |
| gemma4:26b-mlx (no thinking) | **68.6** | 50.0 | 87.5 | 62.5 | 72.0 | 75.0 | 67.6 | 95.5 | 68.8 | 20.0 | 5 min |
| gemma4:12b-mlx (no thinking) | **68.3** | 50.1 | 46.9 | 62.5 | 72.9 | 66.7 | 72.5 | 92.4 | 62.5 | 70.0 | 6 min |
| qwen3.5:27b-mlx (no thinking) | **67.8** | 46.6 | 31.2 | 68.8 | 76.1 | 50.0 | 74.6 | 92.0 | 100.0 | 50.0 | 9 min |
| gemma4:26b-mlx (thinking) | **66.8** | 50.5 | 75.0 | 81.2 | 74.5 | 66.7 | 65.5 | 98.0 | 43.8 | 30.0 | 128 min |
| qwen3.6:27b (no thinking) | **65.5** | 47.4 | 43.8 | 68.8 | 80.9 | 50.0 | 79.6 | 92.2 | 68.8 | 40.0 | 8 min |
| qwen3.5:35b-mlx (no thinking) | **55.5** | 49.0 | 25.0 | 93.8 | 67.4 | 50.0 | 50.9 | 82.8 | 43.8 | 30.0 | 2 min |
| qwen3.5:9b-mlx (no thinking) | **55.1** | 46.4 | 25.0 | 81.2 | 40.9 | 58.3 | 56.9 | 75.1 | 43.8 | 60.0 | 3 min |
| gpt-oss:20b (low reasoning) | **53.8** | 44.4 | 62.5 | 75.0 | 75.6 | 41.7 | 73.3 | 92.0 | 0.0 | 10.0 | 5 min |
| gemma4:e4b-mlx (no thinking) | **51.9** | 37.2 | 12.5 | 56.2 | 47.3 | 75.0 | 69.6 | 92.0 | 62.5 | 0.0 | 1 min |
| gpt-oss:20b (high reasoning) | **51.2** | 47.5 | 56.2 | 81.2 | 52.9 | 75.0 | 57.8 | 86.2 | 0.0 | 0.0 | 124 min |
| mimo-v2.6:latest (no thinking) | **46.4** | 44.1 | 31.2 | 75.0 | 49.6 | 58.3 | 59.0 | 88.2 | 0.0 | 10.0 | 15 min |
| granite4.2:8b (no thinking) | **45.7** | 34.5 | 21.9 | 56.2 | 50.3 | 41.7 | 58.7 | 82.8 | 43.8 | 10.0 | 5 min |
| nemotron-3-nano:30b (no thinking) | **43.2** | 41.8 | 18.8 | 68.8 | 44.7 | 50.0 | 54.9 | 88.8 | 0.0 | 20.0 | 2 min |
| qwen3.5:4b-mlx (no thinking) | **43.2** | 37.5 | 12.5 | 50.0 | 59.1 | 50.0 | 51.8 | 91.3 | 31.2 | 0.0 | 2 min |
| gemma4:e2b-mlx (no thinking) | **42.6** | 36.5 | 31.2 | 62.5 | 48.8 | 13.3 | 58.6 | 82.3 | 43.8 | 0.0 | 1 min |
| qwen3.5:2b-mlx (no thinking) | **37.2** | 35.7 | 34.4 | 81.2 | 38.2 | 36.7 | 37.4 | 69.6 | 0.0 | 0.0 | 1 min |

## Embedding models: the reverse dictionary

A concept's definition (from the shared concept list) must find its Vulcan word among every gloss.

| Model | Recall@1 | Recall@5 | MRR | Time |
|---|---|---|---|---|
| embed: qwen3-embedding:4b | 43.3 | 83.3 | 0.603 | 189 s |
| embed: nomic-embed-text:latest | 17.5 | 52.5 | 0.342 | 53 s |
| baseline: word overlap (no model) | 8.3 | 11.7 | 0.098 | - |
