# RECAST-CoT

**从黑箱语言模型采集和核查过程监督信号**

[English](README.md) · [Hugging Face 数据集](https://huggingface.co/datasets/jerogo/RECAST-CoT) · [提示词](prompts/) · [中文回放示例](examples/sum-zh/)

RECAST 用模型公开的规划回复、执行报告和工具结果，重建第一人称的解题过程。读者可以逐轮核对依据。例如，模型请求浏览器截图，只能说明它尝试检查页面。如果浏览器没有返回图像，页面布局就仍待验证。

![RECAST 的规划、执行、重建和过程监督流程](assets/overview.png)

## Quick Start 快速开始

进入仓库根目录，使用 Python 3.10 或更高版本运行以下命令。离线回放只用标准库，无需配置凭据。

```bash
python recast.py --replay examples/sum-zh --out runs/sum-zh
python -m unittest -v
```

打开 `runs/sum-zh/trace.json`。这个四轮示例比较了两种计算 19 加 23 的方法。初稿漏掉一种备选方案，清洗器要求补回。修订后，执行稿记录写入文件的动作，下一轮再核对返回的两个字节。最终答案为 `42`。示例专为测试流程构造。

每次运行请使用新输出目录。英文示例命令为 `python recast.py --replay examples/sum --out runs/sum`。

## 工作流程

1. **规划**。模型在一次会话中依次回答 17 个固定问题，最后整理计划。独立复核模型引用遗漏的要求。程序核对引文后，最多补问一次，再记录仍未覆盖的内容。
2. **执行**。节点 8 确认计划后开始执行。默认由同一个教师模型按五个角色报告进度。收到明确的内容过滤响应后，改用单验证师模板。使用 `--mode verifier` 可以从第一轮直接采用单验证师，与 100 题 MiniApp 采集方式一致。
3. **重建**。规划和执行阶段各使用一对解码器与清洗器。每轮最多提交三稿。只要有一轮没有获批，就不会导出完整轨迹。归档保留工具事件原序，清洗器引用改写稿的原文，标明事件插入位置。
4. **回放**。程序核对请求摘要和保存的回复，检测归档或提示词是否变化。答案正确性、改写是否忠实仍需独立核查。

[protocol.py](protocol.py) 包含规划检查、四角色复核和事件对齐。[capture.py](capture.py) 负责采集公开对话。[client.py](client.py) 处理模型请求。[recast.py](recast.py) 负责组装与回放。

## 在线采集

在本机环境中设置以下变量。在线模式会将任务和逐轮证据发给你配置的服务，调用可能产生费用。

| 环境变量 | 取值 |
| --- | --- |
| `RECAST_ENDPOINT` | 完整的 HTTPS Chat Completions 接口地址 |
| `RECAST_TOKEN` | 该接口的访问凭据 |
| `RECAST_TEACHER` | 负责规划和执行的模型 |
| `RECAST_REVIEWER` | 支持 JSON 输出的规划复核模型 |
| `RECAST_DECODER` | 负责第一人称改写的模型 |
| `RECAST_CLEANER` | 支持强制函数调用的清洗模型 |

```bash
python recast.py --task examples/task.txt --language zh --files --out runs/live
python recast.py --replay runs/live --out runs/verified
python recast.py --archive runs/live/archive.json --out runs/new-review
```

第一条命令采集并重建新任务，第二条离线回放保存的重建回复，第三条对同一归档重新发起在线重建。默认采集语言为英文。无工具题省略 `--files`。文件工具只在内存中列出、读取和写入文件，程序不会执行生成的代码。执行阶段默认上限为 20 轮。

在线模式会保存 `archive.json` 和 `receipts.json`，全部通过后生成 `trace.json`。请妥善保管运行目录。输入格式见[示例归档](examples/sum-zh/archive.json)。每个调用都需要配对结果，包括失败或中断的调用。可选的 `summary` 仅限同一次运行的同一轮摘要。公开版保留当前逐轮复核逻辑，采用可配置接口和有限的文件工具。历史实验还使用过其他工具、模型组合和编辑流程。

## 中英文提示词

| 阶段 | English | 中文 |
| --- | --- | --- |
| 规划 | [Questions](prompts/planning_cot.en.json) | [规划问题](prompts/planning_cot.zh.json) |
| 复核 | [Coverage](prompts/turn_review.en.json) | [完整性检查](prompts/turn_review.zh.json) |
| 执行 | [Five roles](prompts/execution_five.en.txt) · [Verifier](prompts/execution_verifier.en.txt) | [五角色](prompts/execution_five.zh.txt) · [验证师](prompts/execution_verifier.zh.txt) |
| 重建 | [With tools](prompts/tools.en.json) · [Tool-free](prompts/math.en.json) | [含工具](prompts/tools.zh.json) · [无工具](prompts/math.zh.json) |

规划和执行沿用原有双语模板。四角色重建原稿以英文为主，部分示例为中文。独立的中文重建模板是本次发布补译的版本，尚未验证两种语言的效果是否一致。

## 数据集

[Hugging Face 上的 RECAST-CoT](https://huggingface.co/datasets/jerogo/RECAST-CoT) 按版本和领域分类。读取数据需要另外安装 `datasets`。

```python
from datasets import load_dataset

rows = load_dataset("jerogo/RECAST-CoT", "four-role-math", split="train")
row = rows[0]
print(row["planning_model"], row["execution_model"])
print(row["question"], row["full_cot"][:300])
```

| 版本 | 数学 | 软件工程 |
| --- | ---: | ---: |
| `four-role` | 1,660 | 714 |
| `v0.7-r7` | 134 | 37 |
| `v0.7-r6` | 1,389 | 714 |
| `abcd-20261126` | 18 | 829 |
| `student-v4` 至 `student-v8` | 每版 583 | — |

在版本名后加 `-math` 或 `-software-engineering` 即为加载配置名。5,495 条重建记录和 2,915 条学生风格改写记录存在跨版本重叠。建议先选一个配置，并按题族分组评测。部分任务的规划和执行由不同闭源教师完成。数据卡列出了模型标识、接口别名、题目来源和字段缺失情况。

## 许可

代码和提示词采用 [MIT 许可](LICENSE)。对贡献者有权授权的原创数据部分采用 CC BY 4.0。原题及第三方内容的使用范围见数据卡。
