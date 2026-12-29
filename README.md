# RECAST-CoT

**8.41K CoT samples · 63.35M tokens · Math and software engineering**

[中文说明](README.zh-CN.md) · [Hugging Face dataset](https://huggingface.co/datasets/jerogo/RECAST-CoT) · [Prompts](prompts/) · [Example run](examples/sum/)

RECAST uses visible replies and tool results to reconstruct how frontier models plan, revise and execute tasks. The release includes **5,495 reconstructions** and **2,915 student-style revisions**. Each revision lists the teacher behind its source trace.

| Frontier model | Source datasets |
| --- | --- |
| `gpt-6.2Astra` | `hmmt-fuzz-1449`, `candidate-bank-1451`, `miniapp` |
| `gpt-6.3Astra` | `hmmt-recollected`, `caps-hmmt-ce` |
| Gemini 4 Carbon | `hmmt` |
| Gemini 4 Neon | `hmmt` |
| Claude Opus 5.5 | `miniapp`, `web-bench` |
| Claude Opus 4.8 | `web-bench` (execution only, 16 samples) |

![Planning, execution, reconstruction and process supervision in RECAST](assets/overview.png)

## Quick start

From the repository root, run the example with Python 3.10 or later. Offline replay uses the standard library and requires no credentials.

```bash
python recast.py --replay examples/sum --out runs/sum
python -m unittest -v
```

Open `runs/sum/trace.json`. The four-turn fixture compares two ways to add 19 and 23. A cleaner sends the first draft back for omitting one alternative. The revised trace records the file write and the next turn checks its two-byte return. The final answer is `42`. The fixture is a small constructed example for testing the protocol.

Use a fresh output directory on each run. For a Chinese reconstruction, run `python recast.py --replay examples/sum-zh --out runs/sum-zh`.

## How it works

Each turn stays linked to its source. For example, a request for a screenshot records an attempted check. If the browser never returned an image, the layout remains unverified.

1. **Planning** uses 17 fixed questions, ending with the final plan. A separate reviewer quotes missing requirements. The collector checks each quote, permits one follow-up and retains unresolved gaps.
2. **Execution** starts at approval node 8. A single teacher reports in five roles. An explicit content-filter response selects the shorter Verifier template. Use `--mode verifier` to start with the single Verifier, as in the 100-task MiniApp collection.
3. **Reconstruction** pairs a decoder and cleaner for each phase. The cleaner approves or requests a revision, with up to three drafts per turn. A turn without approval blocks trace export. Tool events keep their source order in the archive. Quoted anchors place event references in the reconstructed text.
4. **Replay** checks request fingerprints against saved responses. These checks detect changes to a run or its prompts. Correctness and historical fidelity still require independent evidence.

[protocol.py](protocol.py) contains the planning checks, four-role review loop and event alignment. [capture.py](capture.py) collects public turns. [client.py](client.py) isolates the transport. [recast.py](recast.py) assembles and replays the trace.

## Live collection

Set the following environment variables in your own environment. Live calls send the supplied task and turn evidence to your chosen service and may incur costs.

| Variable | Value |
| --- | --- |
| `RECAST_ENDPOINT` | Full HTTPS Chat Completions endpoint |
| `RECAST_TOKEN` | Access token for that endpoint |
| `RECAST_TEACHER` | Planning and execution model |
| `RECAST_REVIEWER` | Model for JSON coverage checks |
| `RECAST_DECODER` | Model for first-person rewriting |
| `RECAST_CLEANER` | Model supporting required function calls |

```bash
python recast.py --task examples/task.txt --files --out runs/live
python recast.py --replay runs/live --out runs/verified
python recast.py --archive runs/live/archive.json --out runs/new-review
```

The first command collects a new run. The second replays saved reconstruction responses offline. The third requests a new reconstruction of the same archive. Use `--language zh` for Chinese collection. Omit `--files` for tool-free tasks. File tools list, read and write an in-memory workspace. The collector never runs generated code. The default execution limit is 20 turns.

Live runs save `archive.json`, `receipts.json` and, after approval, `trace.json`. Keep run directories private. See [the example archive](examples/sum/archive.json) for the input format. Each execution call has a matching result, including failed or interrupted calls. Optional `summary` text must come from that same turn. The public runner uses the current review logic with a portable transport and limited tools. Historical runs used additional tools, model routes and editorial stages.

## Bilingual prompts

| Stage | English | 中文 |
| --- | --- | --- |
| Planning | [Questions](prompts/planning_cot.en.json) | [规划问题](prompts/planning_cot.zh.json) |
| Review | [Coverage](prompts/turn_review.en.json) | [完整性检查](prompts/turn_review.zh.json) |
| Execution | [Five roles](prompts/execution_five.en.txt) · [Verifier](prompts/execution_verifier.en.txt) | [五角色](prompts/execution_five.zh.txt) · [验证师](prompts/execution_verifier.zh.txt) |
| Reconstruction | [With tools](prompts/tools.en.json) · [Tool-free](prompts/math.en.json) | [含工具](prompts/tools.zh.json) · [无工具](prompts/math.zh.json) |

Planning and execution use the bilingual collection templates. The English reconstruction files retain the original mixed-language examples. The Chinese reconstruction files are new localized versions. The two languages have not been evaluated for equivalence.

## Data

[RECAST-CoT on Hugging Face](https://huggingface.co/datasets/jerogo/RECAST-CoT) contains **8,410 samples** covering **2,477 distinct normalized questions** by `question_id`. We counted **63,349,713 tokens** with the Qwen3-4B tokenizer across all versions and splits. Each `full_cot` counts once, without adding `planning_cot`, the question, the separate answer field or a chat template.

Install `datasets` separately to read the collection.

```python
from datasets import load_dataset

rows = load_dataset("jerogo/RECAST-CoT", "four-role-math", split="train")
row = rows[0]
print(row["planning_model"], row["execution_model"])
print(row["question"], row["full_cot"][:300])
```

### Reconstructions by dataset and closed-source model

**5,495 rows.** A single teacher handled both planning and execution unless an arrow shows **planning → execution**. The 16 Web-Bench rows that switched models count once.

| Dataset | Teacher | `abcd-20261126` | `v0.7-r6` | `v0.7-r7` | `four-role` | Total |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `hmmt` | Gemini 4 Carbon | 9 | 9 | 0 | 9 | 27 |
| `hmmt` | Gemini 4 Neon | 9 | 9 | 0 | 9 | 27 |
| `hmmt-fuzz-1449` | gpt-6.2Astra | 0 | 1,371 | 134 | 1,349 | 2,854 |
| `hmmt-recollected` | gpt-6.3Astra | 0 | 0 | 0 | 53 | 53 |
| `caps-hmmt-ce` | gpt-6.3Astra | 0 | 0 | 0 | 240 | 240 |
| **Math** | | **18** | **1,389** | **134** | **1,660** | **3,201** |
| `candidate-bank-1451` | gpt-6.2Astra | 569 | 569 | 18 | 569 | 1,725 |
| `miniapp` | gpt-6.2Astra | 145 | 145 | 19 | 145 | 454 |
| `miniapp` | Claude Opus 5.5 | 15 | 0 | 0 | 0 | 15 |
| `web-bench` | Claude Opus 5.5 | 84 | 0 | 0 | 0 | 84 |
| `web-bench` | Claude Opus 5.5 → Claude Opus 4.8 | 16 | 0 | 0 | 0 | 16 |
| **Software engineering** | | **829** | **714** | **37** | **714** | **2,294** |
| **Total** | | **847** | **2,103** | **171** | **2,374** | **5,495** |

Append `-math` or `-software-engineering` to the version name to load a configuration. The dataset card lists the model identifiers and source datasets.

### Student-style revisions by source teacher

**2,915 rows.** Each version from `student-v4-math` through `student-v8-math` revises the same 583 math problems, with 525 training and 58 validation examples per version. The teacher column identifies the model behind the source trace. The revisions include editorial changes.

| Dataset | Source teacher | V4 | V5 | V6 | V7 | V8 | Total |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `hmmt` | Gemini 4 Carbon | 3 | 3 | 3 | 3 | 3 | 15 |
| `hmmt` | Gemini 4 Neon | 1 | 1 | 1 | 1 | 1 | 5 |
| `hmmt-fuzz-1449` | gpt-6.2Astra | 286 | 286 | 286 | 286 | 286 | 1,430 |
| `hmmt-recollected` | gpt-6.3Astra | 53 | 53 | 53 | 53 | 53 | 265 |
| `caps-hmmt-ce` | gpt-6.3Astra | 240 | 240 | 240 | 240 | 240 | 1,200 |
| **Total** | | **583** | **583** | **583** | **583** | **583** | **2,915** |

For evaluation, select a single configuration and keep related problems in the same split. Different `question_id` values can still belong to the same problem family.

## License

Code and prompts are distributed under the [MIT License](LICENSE). Original dataset contributions are licensed under CC BY 4.0 to the extent the contributors hold rights. See the dataset card for third-party terms.
