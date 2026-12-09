# Which open models can build a language? (8 Dec 2026)

The UTP asks models to do eight kinds of language work. This page lists the open models worth trying, how they are
tested, and the control result they are measured against. The test is `utp/eval/bench.py`; the scores are in
`utp/eval/RESULTS.md`. The aim is to choose the models `utp.py setup` offers for each machine and role: **build**
(dictionary and sentence work, on the home model server), **chat** (the tutor, on the Surface or the server) and
**embeddings** (meaning-based library search, `utp/core/library.py`).

## What a model has to be good at

From the places the UTP calls a model (`expand.py`, `workshop.py`, `llm.py`, the tutor and the chat):

1. **Apply rules exactly.** Ordered sound laws and root-shape rules, letter by letter. Small models fail here first:
   their tokens do not line up with letters, and without a thinking step they guess.
2. **Build, don't invent.** Make a word from the words offered, with the right joins (`-` for words, `+` for endings),
   and never a new root unless asked.
3. **Know what already exists.** Reuse a word that carries the meaning under another gloss; skip what Vulcan does not
   have (Earth animals, meat, Earth customs).
4. **Use the grammar.** Word order, endings and evidentials from a summary, with only the dictionary words given.
5. **Follow a long prompt and answer in JSON.** The real word-batch prompt is about 10,000 tokens: design notes,
   library passages, the grammar card and some 500 building blocks.
6. **Know other languages.** Good builds cite a parallel (Latin, Japanese, German) in `basis`.

## The test (`python -m utp.eval.bench`)

84 items from Vulcan, the same on every run (fixed seed). Code checks every answer, using the language's own tools,
so no score depends on anyone's opinion:

| Family | Items | What is asked | Checked by |
|---|---|---|---|
| sound | 16 | Apply the sound laws to a proto-form: Standard Vulcan and Romulan | `tools/sca.py` |
| shape | 16 | Is this a legal Proto-Vulcan root? (half are) | `shape_ok` in `tools/lexicon.py` |
| build | 16 | Make a word for a meaning from the words offered | valid joins (40) + the dictionary's own choice of parts (60) |
| reuse | 12 | Reuse a word, build a new one, or skip? | the decisions in `tools/coverage.py` |
| translate | 10 | English to Vulcan, with a grammar summary and a dictionary excerpt | today's render of the phrasebook line |
| read | 10 | Vulcan to English, with the same help | content-word overlap with the phrasebook English |
| batch | 2 | The real word-batch prompt (8 words on kinship; 8 on machines and services) | `expand.validate`: kept built words count, new roots and rejects do not |
| sentences | 2 | The real sentence prompt (5 meaning frames each) | the grammar renders each frame and parses it back |

The embedding test is a **reverse dictionary**. A definition from the shared concept list, such as "The mother of one
of someone's parents", has to find its Vulcan word among all 5,126 glosses. It is scored by recall@1, recall@5 and
MRR against a word-overlap baseline that uses no model.

Commands:

```
python -m utp.eval.bench run local qwen3.8:27b-mlx --no-think   # a model on the home server; thinking off
python -m utp.eval.bench run local qwen3.8:27b-mlx --think      # the same with thinking (slower)
python -m utp.eval.bench embed local qwen3-embedding:4b
python -m utp.eval.bench report
```

Ollama models are asked through Ollama's own endpoint with a 24k-token context and a token budget per answer, thinking
included: 4,096 tokens for short items and 16,384 for batch and sentence items. Without these limits a thinking model
can think past the 5-minute timeout on a single item. That happened in the first smoke test.

## The control: Claude Opus 5.5, **91.1**

For the control run I answered all 84 prompts in this session from the prompt file alone. I used no tools and did not
look at the dictionary, the sound-law code or the answer key, which is the same position a model is in. The answers
are in `utp/eval/control_answers.json`; `python -m utp.eval.bench score utp/eval/control_answers.json NAME`
re-scores them.

| sound | shape | build | reuse | translate | read | batch | sentences |
|---|---|---|---|---|---|---|---|
| 100 | 100 | 96.2 | 83.3 | 96.2 | 98.0 | 75.0 | 80.0 |

Read this with two cautions:

- **Home advantage.** Claude sessions built most of the Vulcan dictionary, so on *build* and *reuse* the control is
  partly grading its own habits. One item was also seen earlier in this session: *star system* is *muneot*, star +
  collective. The control answered star-system anyway and lost 40 points on it.
- **Where the control lost points.** Three of eight kinship words already existed (heir, sibling-in-law, and the
  household head under its Romulan entry). Heater already existed. Two sentence frames failed the round trip. The
  control reused *desert cat* for the Earth quoll, which the dictionary skips. It skipped *sunbathe*, which the
  dictionary has marked to add.

## The shortlist

These are already on the home model server (an Apple Silicon machine; MLX builds). Testing them needs no downloads.

| Class | Model on the server | Why it is a candidate |
|---|---|---|
| Build, 27 to 35B | **qwen3.8:27b-mlx** (the current build model) | Newest Qwen (Aug 2026), Apache 2.0, strong reasoning and multilingual |
| | qwen3.6:27b, qwen3.5:27b-mlx, qwen3.5:35b-mlx | Same family, older: tells whether 3.8 is worth its speed |
| | **gemma4:31b-mlx** | Google's dense flagship; strong multilingual knowledge |
| | **gemma4:26b-mlx** (mixture of experts, about 4B active) | Near-27B quality at small-model speed, if it holds up |
| | **gpt-oss:20b** | OpenAI's open model; adjustable reasoning; good at following rules |
| Mid, 8 to 12B | gemma4:12b-mlx, qwen3.5:9b-mlx, mimo-v2.6, granite4.2:8b | For a 16 GB machine, or a fast build model |
| Edge, 4B and under | qwen3.5:4b-mlx, qwen3.5:2b-mlx, gemma4:e4b-mlx, gemma4:e2b-mlx | Chat on the Surface Pro 5 (now qwen3:1.7b) |
| Embeddings | **qwen3-embedding:4b**, nomic-embed-text | Meaning search in the library |

Left out:

- The community fine-tunes on the server (the abliterated, "uncensored" and "heretic" variants, and the psychology
  and medical tunes). Setup should only offer official releases, and their changes are not aimed at language work.
- `studio-27b` and `studio-9b`, which look like local builds of another model. Test them only if you know what they
  are.

**Worth downloading later**, only with your go-ahead:

- qwen3-embedding:0.6b and embeddinggemma (300M): small enough to embed on the Surface.
- Microsoft's harrier-oss-v1 (0.6B, MIT): it led the multilingual embedding tables in late 2026, but I found no Ollama
  build.
- A newer mid-size model if one appears in the Ollama library. Some web lists name models (Inkling 2 Mini, Nemotron 3.5)
  that I could not confirm, so check the library before pulling anything.
- The giant open models (Qwen3.8's 2.4-trillion-parameter flagship, Mistral Medium 3.5 at about 80 GB) need more
  memory than the server has.

## First results

- **Embeddings.** qwen3-embedding:4b finds the right word first 43% of the time and in the top five 83% of the time.
  nomic-embed-text manages 18% and 53%; word overlap manages 8% and 12%. qwen3-embedding:4b is the clear pick for the
  library. Its 0.6B sibling is the one to test for the Surface.
- **Smoke test.** qwen3.5:2b with thinking off answered in a fraction of a second per item. It scored 42.8 on sound,
  shape and build: right on most root shapes, but it invented parts and joined endings wrongly. That fits the
  prediction that small models need a thinking step for rule work. The full sweep is still to run.

## Findings about the UTP itself

1. **The sentence prompt offers too few words.** "At the market" gives the model one key (*market*), with no everyday
   verbs (go, have, want, give). Every model then has to guess or stay inside that word. The test uses topics with
   richer lists. The fix is to add the most common words to every sentence prompt (`expand.sentence_prompt`).
2. **`corpus/phrasebook.csv` stores old spellings.** 231 of its 286 Vulcan lines predate the 18 Nov screen spellings
   (*nash-ve* for *nash-veh*, *sarla* for *sarlah*). The published phrasebook renders from templates and is right.
   The stored column misleads anything that reads it. The test uses today's render.
3. **The word-batch prompt's "meanings already near this topic" list is thin.** For kinship it listed only the
   Romulan household head, so the control proposed three meanings that already existed. A model cannot avoid a
   duplicate it is not shown.
4. **The Surface's edge setup cannot take the build prompts.** Its 2,048-token context cannot hold a 10,000-token
   batch prompt. That's expected, since edge models are for chat only, but setup should say so.

## Next

Run the full test on the shortlist. Do each model with thinking off (minutes per model), then the best five with
thinking on (up to a few hours each on the 27 to 35B models). Then set `utp/core/setup.py`'s model list from the
results: the build model, a chat model per memory size, and qwen3-embedding for search.

Sources consulted for the shortlist: [Hugging Face: open models to run locally in 2026](https://huggingface.co/blog/daya-shankar/open-source-llm-models-to-run-locally),
[BenchLM: best Ollama models, December 2026](https://benchlm.ai/best/ollama-models),
[Alibaba releases Qwen3.8-27B under Apache 2.0](https://www.eweek.com/news/alibaba-qwen3-8-27b-license-apac-china/),
[Ollama: qwen3-embedding](https://ollama.com/library/qwen3-embedding:latest),
[Ollama: embeddinggemma](https://registry.ollama.ai/library/embeddinggemma),
[Microsoft's open embedding model (Harrier)](https://blogs.bing.com/search/April-2026/Microsoft-Open-Sources-Industry-Leading-Embedding-Model),
[best open embedding models, Nov 2026](https://getaight.ai/blog/best-embedding-models/),
[ConlangCrafter (arXiv 2508.06094)](https://arxiv.org/abs/2508.06094v3),
[IASC, an interactive conlang system (ACL Findings 2026)](https://aclanthology.org/2026.findings-acl.1455.pdf).
