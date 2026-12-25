# 复现实验

[返回首页](../README.md) · [数据与指标](data.md)

在仓库根目录运行以下命令。建议使用 Python 3.11。离线核验只用标准库，重新生成 PDF 和发起新推理各有独立依赖。

## 1. 检查已有结果

```bash
python -m unittest discover -s tests -v
python experiment/audit_math.py
python analysis/score.py
python analysis/build_item_review.py
```

测试从开发集重新构建初筛、独立追问和论证请求，按 ID 回放存档的模型回答，检查截断重试与合并逻辑。对于中点，测试从归档请求提取已使用的前缀，检查它是完整论证的有效句末前缀，再比对所有中点和终点提示。该流程不会加载模型，也没有用原分词器重新计算中点。

预期为 360 条命题核验通过，36/72 组入选，144 道配对追问，四种条件分别答对 66、71、74、75 道。离线测试还会比对原评分文本、逐题表及汇总指标。默认输出在 `build/` 下，原始存档保持不变。Windows 终端如遇中文编码问题，可在 `python` 后增加 `-X utf8`。

只需查看论证时，直接打开 [查询页](../reports/item_review.html)。如需重新生成本轮的固定报告，可在单独的 Python 3.11 环境执行以下命令。

```bash
python -m pip install -r analysis/requirements.txt
python analysis/make_report.py
```

生成文件为 `build/report.pdf`。原版使用微软雅黑与 Arial。Linux 可使用文泉驿正黑和 Liberation Sans。也可用 `--font-dir DIR` 指定包含 `CN.ttf`、`CN-Bold.ttf`、`Latin.ttf`、`Latin-Bold.ttf` 四个静态 TrueType 字体的目录。字体变化可能改变分页内的文字位置。字体文件不在仓库内。

报告与查询页为本次固定样本设计，包含本轮数字的检查和人工撰写的分析。其他运行请用 `analysis/score.py` 生成新表。

## 2. 只生成初筛请求

```bash
python experiment/run_dev.py --name preview --prepare-only
```

输出到 `runs/preview/`，包含 360 条请求和对应的答案映射。此命令不发起推理。新一轮实验请使用不同的运行名。

## 3. 使用本地模型做新一轮推理

需要一个可访问的、兼容 OpenAI Chat Completions 接口的 vLLM 服务，以及本地模型分词器目录。权重和服务端环境由运行者单独管理。原运行使用 NVIDIA A100 80GB、Python 3.10.20、PyTorch 2.10.0+cu128、Transformers 4.57.6 和 vLLM 0.17.0。详见 [环境记录](../results/qwen35_dev/manifest.json)。

下方为 Linux 示例，将路径换成本地的模型目录。在已安装兼容 vLLM 的服务端环境中，若没有现成服务，可以单独启动一个仅监听本机的实例。

```bash
vllm serve /path/to/Qwen3.5-9B --served-model-name Qwen3.5-9B --host 127.0.0.1 --port 8000 --max-model-len 16384
```

在客户端环境中运行以下命令。若服务需要认证，通过当前进程的 `API_KEY` 环境变量提供。请求中包含未公开的开发题和模型论证，请只选择有权接收这些数据的服务。

```bash
python -m pip install -r experiment/requirements.txt
python experiment/run_dev.py --name qwen-dev-01 --url http://127.0.0.1:8000/v1/chat/completions --model Qwen3.5-9B --tokenizer /path/to/Qwen3.5-9B
python analysis/score.py --run-dir runs/qwen-dev-01 --out runs/qwen-dev-01/score
```

中断后用同一条推理命令追加 `--resume`。已有记录按请求 ID 和配置散列复用，配置不一致时会停止。新运行仅写入 `runs/<name>/`，不自动加入 Git。新入组数取决于本次 Q0 结果，未必等于 36。

## 4. 执行细节和与原运行的差异

1. 原实验的 `pilot.py` 负责提示、ID、回放和评分。整理版将 JSONL 写入函数内置，数据路径改为仓库相对路径，沿用 900 秒的请求超时设置。独立数学核验脚本改为校验 72 组开发题。
2. 新增的 `run_dev.py` 代替原来依赖固定服务器路径与进程号的分阶段脚本。温度为 0，并显式传入 `chat_template_kwargs.enable_thinking=false`。所有短答上限为 16 个词元。每组仅按 0% 原题是否正确入组。
3. 写作阶段只给题设与原题。上限从 1,536 开始，只有截断的论证才以 3,072 和 8,192 重试。如仍截断，或缺少独立结论行，则终止回放。历史运行先使用 4,096 上下文，再扩到 16,384。示例从启动时就使用 16,384。
4. 50% 取最接近正文半数词元的内部句末。无内部句末时中点为空。100% 移除独立结论行，正文里的自然判断仍保留。测量对象为回放可见论证后的作答变化。
5. 本仓库可从原始输出复算历史分数。重新推理可能受模型文件、分词器、服务配置和硬件影响，即使温度为 0，也可能得到不同回答。

更细粒度的操作可运行 `python experiment/pilot.py make --help`。其中 `manual` 是原方案提供的可选人工证明条件，未纳入本轮结果。
