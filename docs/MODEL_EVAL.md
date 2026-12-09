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
included. Without thinking the budget is 4,096 tokens for short items and 16,384 for batch and sentence items, and
answers are greedy (temperature 0). With thinking the short budget is 8,192, because working through the sound laws
takes a thinking model 3,000 to 7,000 tokens. Thinking runs also keep the model's own sampling settings, with a fixed
seed. At temperature 0, gemma4 re-checked the same letters until it ran out of tokens on every item, and the model
makers advise against greedy decoding with thinking on. `python -m utp.eval.bench rescore` adds the forgiving score
(see the results below) to every saved run.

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
| | nemotron-3-nano:30b (NVIDIA; mixture of experts, about 3B active) | Fast; found on the server during the sweep |
| | translategemma:27b (Google; made for translation) | Could not be tested: the server's Ollama fails to load it |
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

## Results (9 Dec 2026)

Every model on the shortlist ran all 84 items with thinking off. The three strongest ran again with thinking on, and
so did gpt-oss, since it is built for reasoning. All scores are in `utp/eval/RESULTS.md`.

**One slip counts for a lot, so there are two scores.** The prompts show each word as `{key} spelling: meaning`, for
example `{new} kaun: new (adjective)`, and ask for keys. Most models now and then write the spelling in the braces
(`{kaun}-{ve}`) or give a reuse answer as a spelling (`reuse zham` for *weep*). The real validator rejects both, so
the strict score counts them as wrong. The forgiving score maps a spelling back to its key wherever only one key has
that spelling. That is what a model will score once the stack accepts spellings (see the findings below). Rankings
here use the forgiving score.

| Model | Forgiving | Strict | Time for 84 items |
|---|---|---|---|
| Claude Opus 5.5 (control) | 91.1 | 91.1 | (by hand) |
| **gemma4:31b**, thinking | **84.3** | 80.4 | 98 min |
| **gemma4:31b**, no thinking | **81.0** | 71.7 | 11 min |
| qwen3.8:27b, thinking | 80.0 | 68.5 | 68 min |
| qwen3.8:27b, no thinking | 71.3 | 54.7 | 14 min |
| gemma4:26b (mixture of experts), no thinking | 68.6 | 50.0 | 5 min |
| gemma4:12b, no thinking | 68.3 | 50.1 | 6 min |
| qwen3.5:27b, no thinking | 67.8 | 46.6 | 9 min |
| gemma4:26b, thinking | 66.8 | 50.5 | 128 min |
| qwen3.6:27b, no thinking | 65.5 | 47.4 | 8 min |
| qwen3.5:35b, qwen3.5:9b, gpt-oss:20b (low or high reasoning) | 51 to 56 | 44 to 49 | 2 to 124 min |
| gemma4:e4b, the best small model | 51.9 | 37.2 | 1 min |
| mimo-v2.6, granite4.2:8b, nemotron-3-nano:30b, qwen3.5:4b, gemma4:e2b, qwen3.5:2b | 37 to 46 | 35 to 44 | 1 to 15 min |

What the scores say:

- **gemma4:31b is the best open model for building Vulcan.** It is the best model on the server with thinking on and
  with thinking off. Without thinking it already gets 91 on the sound laws and 88 on building words, the two rule
  tasks where every other model drops. With thinking it is 7 points short of the control.
- **Thinking helps the dense models and hurts the rest.** qwen3.8 gains 9 points with thinking and gemma4:31b gains 3.
  gemma4:26b loses 2 and takes 25 times as long: it ran out of its budget on 9 items. gpt-oss at high reasoning ran out
  on 18 items, including both word batches. Thinking pays where a model has the depth to use it.
- **Word batches favour Qwen.** qwen3.8 kept 15 or 16 of 16 proposed words with and without thinking, and qwen3.5:27b
  kept all 16. gemma4:31b kept 14 without thinking and 11 with it. Every word it lost was one the dictionary
  already has (computer, electricity, network). There are
  only two batch items, so this is a lean, not a verdict.
- **Reading Vulcan is easy; rules are hard.** Nearly every model reads Vulcan to English at 82 to 98, with the grammar
  and a dictionary excerpt in hand. Sound laws split the field: 91 for gemma4:31b, under 50 for most of the rest.
- **Small models are for chat, not building.** The best model at 4B or under, gemma4:e4b, reads Vulcan at 92 but
  manages 12.5 on the sound laws and no sentence frames at all.
- **Not for language work:** gpt-oss:20b (no valid word batch at any reasoning level), mimo-v2.6 (with thinking off it
  reasons aloud in the answer itself, and runs out of tokens on 7 items), nemotron-3-nano and granite4.2.
- **translategemma:27b is untested.** The server's Ollama cannot load the model's image part ("key not found:
  gemma3.attention.layer_norm_rms_epsilon"). A fresh download or an Ollama update may fix it.
- **Embeddings:** qwen3-embedding:4b finds the right word first 43% of the time and in the top five 83% of the time.
  nomic-embed-text manages 18% and 53%, and word overlap 8% and 12%. qwen3-embedding:4b is the clear pick for the
  library.

Caveats: thinking runs sample (a fixed seed, but one run each), so a few points either way is noise. The control has
the home advantage described above. One build item can't be answered in the format asked: science words follow the
canon phrase pattern *mik t'X* (`{inquiry} t'+{beast}`), so no answer in `{key}` pieces can match it in full.

### Recommendation

| Role | Model | Why |
|---|---|---|
| Build, on the home server | **gemma4:31b-mlx**, thinking off for word and sentence batches; thinking on for sound-law and etymology work | Best at everything rule-shaped; 11 minutes without thinking |
| Second build model | qwen3.8:27b-mlx with thinking (the current build model) | Best word batches; keep it for batch runs and as a cross-check |
| Fast build or 32 GB machine | gemma4:26b, thinking off | 68.6 in 5 minutes |
| 16 GB machine | gemma4:12b, thinking off | 68.3; ties the 26B at half the memory |
| 8 GB machine (the Surface) | gemma4:e4b, to try against today's qwen3 | Best small model here; reads Vulcan at 92 |
| Library search | qwen3-embedding:4b on the server | Recall@5 of 83 against nomic's 53 |

Nothing here needs a download on the server. Setup's chat list (`MODELS` in `utp/core/setup.py`) still offers qwen3
1.7B, 4B-instruct, 8B and 14B. The test did not cover them, so changing that list waits on your go-ahead and on a
test on the Surface itself.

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

5. **Spellings in place of keys cost the mid-size and large models 9 to 21 points.** The word lists show `{key} spelling`, and
   models copy the spelling into the braces. The real word-batch run rejects those words just as the test does.
   `expand.validate` could map a spelling, or a bare key, back to its `{key}` before checking, the way the test's
   forgiving score does. A model would then keep words it already chose correctly.
6. **Thinking must not run at temperature 0.** Any UTP call that turns thinking on should keep the model's own
   sampling settings. Greedy decoding made gemma4 loop until it ran out of tokens.

## Next

- Let `expand.validate` accept spellings and bare keys (finding 5).
- Make gemma4:31b-mlx the build model in Settings, keeping qwen3.8 as the second.
- Try gemma4:e4b on the Surface against today's chat model, then update setup's `MODELS` (a download, so only with
  your go-ahead).

Sources consulted for the shortlist: [Hugging Face: open models to run locally in 2026](https://huggingface.co/blog/daya-shankar/open-source-llm-models-to-run-locally),
[BenchLM: best Ollama models, December 2026](https://benchlm.ai/best/ollama-models),
[Alibaba releases Qwen3.8-27B under Apache 2.0](https://www.eweek.com/news/alibaba-qwen3-8-27b-license-apac-china/),
[Ollama: qwen3-embedding](https://ollama.com/library/qwen3-embedding:latest),
[Ollama: embeddinggemma](https://registry.ollama.ai/library/embeddinggemma),
[Microsoft's open embedding model (Harrier)](https://blogs.bing.com/search/April-2026/Microsoft-Open-Sources-Industry-Leading-Embedding-Model),
[best open embedding models, Nov 2026](https://getaight.ai/blog/best-embedding-models/),
[ConlangCrafter (arXiv 2508.06094)](https://arxiv.org/abs/2508.06094v3),
[IASC, an interactive conlang system (ACL Findings 2026)](https://aclanthology.org/2026.findings-acl.1455.pdf).
