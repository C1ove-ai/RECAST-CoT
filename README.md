# RECAST-CoT

**Eliciting and auditing process supervision from black-box language models**

[中文说明](README.zh-CN.md) · [Hugging Face dataset](https://huggingface.co/datasets/jerogo/RECAST-CoT) · [Prompts](prompts/) · [Example run](examples/sum/)

RECAST turns public planning replies, execution reports and tool results into a first-person account of how a task was approached. Each turn stays linked to its source. For example, a request for a screenshot records an attempted check. If the browser never returned an image, the layout remains unverified.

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

[RECAST-CoT on Hugging Face](https://huggingface.co/datasets/jerogo/RECAST-CoT) groups rows by version and domain. Install `datasets` separately to read the collection.

```python
from datasets import load_dataset

rows = load_dataset("jerogo/RECAST-CoT", "four-role-math", split="train")
row = rows[0]
print(row["planning_model"], row["execution_model"])
print(row["question"], row["full_cot"][:300])
```

| Configuration family | Math | Software engineering |
| --- | ---: | ---: |
| `four-role` | 1,660 | 714 |
| `v0.7-r7` | 134 | 37 |
| `v0.7-r6` | 1,389 | 714 |
| `abcd-20261126` | 18 | 829 |
| `student-v4` through `student-v8` | 583 each | — |

Append `-math` or `-software-engineering` to a family name. The 5,495 reconstructions and 2,915 student-style revisions overlap across versions. Prefer a single configuration and group related tasks before evaluation. The recorded closed teacher can differ by phase. The dataset card documents model identifiers, aliases, source families and missing fields.

## License

Code and prompts are distributed under the [MIT License](LICENSE). Original dataset contributions are licensed under CC BY 4.0 to the extent the contributors hold rights. See the dataset card for third-party terms.
