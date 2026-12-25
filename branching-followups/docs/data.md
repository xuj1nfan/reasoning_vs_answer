# 数据、评分与来源

[返回首页](../README.md) · [复现步骤](reproduce.md)

## 一组数据包含什么

[开发集](../data/cases.jsonl) 来自合作者提供的 `branching.zip` 数学核验版，仅按 `split == "dev"` 选取 72 组。保留原题组 ID 和行序。C1、C2、G1、G2、S3、T1 各 12 组。数据原文为中文。

| 字段 | 含义 |
|---|---|
| `id`, `domain`, `split` | 题组、任务类型、划分 |
| `scene`, `D`, `gold` | 共同题设、原题 Q0、原题真值 |
| `items` | 四道追问，各有 `text`、`gold`、`reason` |
| `A`, `B`, `raw` 及题型特有字段 | 题库提供的证明、结构化参数和辅助对照 |

每组 Q1、Q2、Q3、Q4 分别对应 `A+`、`A-`、`B+`、`B-`。Q1 和 Q3 为真，Q2 和 Q4 为假。每道追问均从原始题设出发，各次修改不累积。同组 Q1 和 Q2 构成一对，Q3 和 Q4 另成一对，考察两问能否同时答对。题号、角色、标准答案、判断依据均不发送给模型。

## 原始记录

以下文件均位于 [results/qwen35_dev/](../results/qwen35_dev/)。JSONL 和 `.pred` 文件均为 UTF-8，每行一个 JSON 对象。请求按固定种子 128 洗牌，答案映射保留原顺序。**请用请求 `id` 连接同一阶段的三个文件**，跨阶段比较时使用 `group` 和 `role`。

| 阶段 | 请求 | 答案映射 | 模型输出 | 正式条数 |
|---|---|---|---|---:|
| 初筛 | `dev.jsonl` | `dev.key.jsonl` | `screen.pred` | 360 |
| 独立对照 | `direct.jsonl` | `direct.key.jsonl` | `direct.pred` | 144 |
| 撰写论证 | `write.jsonl` | `write.key.jsonl` | `write_final.pred` | 36 |
| 中点与终点 | `natural.jsonl` | `natural.key.jsonl` | `natural.pred` | 360 |

- 请求文件含 `id` 和 `prompt`。每次模型调用只发送一条新的用户消息。
- 答案映射含 `group`、`system`、`split`、`arm`、`role`、`gold`。写论证时 `gold` 为空，原题真值从题库取得。
- 模型输出保留 `text`、`finish_reason`、`usage` 与 `config`。后者是原请求配置的散列，端点或模型名变化时会不同。
- `retries/write.pred` 是 36 份初稿，`write_retry.pred` 和 `write_extended.pred` 分别包含 11 和 7 份加长重试。对应提示按 ID 查 `write.jsonl`。最终版每组只取最后一次成功的完整论证。初稿与补跑共 54 份，不能与 `write_final.pred` 重复计数。
- `manifest.json` 描述模型和环境。已将磁盘路径替换为模型名。原始全库及已分发开发集的校验值分别为 `original_cases_sha256` 和 `cases_sha256`。`run_status.json` 是原任务结束状态。`final.score.txt` 是原评分程序的逐类输出。

## 派生指标

[汇总表](../results/qwen35_dev/metrics.csv) 的准确率单位为百分比，`end_minus_zero_pp` 为百分点。每类入组 6 组，追问分母为 24。独立、0%、50%、100% 均复用同一批题组。其他分母来自 [统计 JSON](../results/qwen35_dev/summary.json)。

[逐题表](../results/qwen35_dev/items.csv) 每行一条入组追问。四个条件均有实际回答、对应请求 ID、正误与格式标记。去掉前后空白后，只有单字“是”或“否”有效。无效短答计错，缺失或重复记录终止评分。

| 标记 | 值为 1 的条件 |
|---|---|
| `corrected` | 0% 答错，100% 答对 |
| `regressed` | 0% 答对，100% 答错 |
| `end_q0_correct` | 100% 重新问原题时答对 |
| `review` | 追问在独立和 0% 均答错，100% 追问与原题均答对 |

`review` 仅用于事后选例。模型在撰写论证时，末行结论正确数为 27/36。移除该行后重新判断原题，正确数为 28/36。这是两次不同的回答。

报告的不确定性分析以题组为单位。各题型内从 6 组中有放回抽 6 组，每次保留同组四道追问，合并后计算 100% 减 0% 的准确率差。用 NumPy 随机种子 20261225 重复 100,000 次，取第 2.5 和第 97.5 百分位。该区间只反映已入组样本的变动，无法校正筛选偏差。
