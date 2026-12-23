# 已知答案之后

Post-Answer Branching

徐劲帆 · 研究汇报 · 2026 年 12 月

[引言](#question) · [相关工作](#related) · [两种证明](#example) · [分叉追问](#experiment) · [文献](#references)

<a name="question"></a>

## 一 引言

在一些问题上，大语言模型在推理的极早期，甚至在第 0 步，就能给出最终答案<sup>[[1](#ref1), [2](#ref2)]</sup>。有时，启发式线索影响了模型的选择，随后的解释却对此只字不提，看起来像是在为既有结论寻找理由<sup>[[3](#ref3)]</sup>。从“删去这段推理不影响原答案”推到“这段推理是多余的”，还需要一个前提——推理的价值完全取决于它对当前答案的贡献。

在法律推理中，裁判说理的价值从来不止于了结眼前的个案。即便判决结果早已明确，法官仍有理由阐明哪些事实决定了结论、规则适用于何种情形、例外的边界又在哪里。到了下一案，这些区分可能恰好成为裁判的依据。

同样，模型在解释一个已经答对的问题时，也可能把原先隐含的前提及其推理关系写出来。对眼前的结论而言，这一步或许多余。对尚未提出的问题而言，它可能恰好是缺少的一步。

> 推理可能没有改变模型对当前问题的回答，<br>
> 却改变了模型能够回答的问题集合。

为检验这一命题，我们提出 **“已知答案—多阶段分叉追问”（Post-Answer Branching）** 评测协议。沿同一段推理，在开始前、中途和结束时分别提出相同的追问，观察原题答案保持不变时，模型能否逐渐答对更多新题。

<a name="related"></a>

## 二 相关工作 *Related Work*

思维链忠实度研究通过干预推理文字或输入线索，考察模型写下的理由在多大程度上解释了它的选择<sup>[[1](#ref1), [3](#ref3)]</sup>。过度思考与提前停止研究则考察，答案趋于稳定后还能省去多少计算而不损失原题准确率<sup>[[2](#ref2), [4](#ref4), [5](#ref5)]</sup>。两者都以原题为评价对象。

关于后续任务，已有研究发现，示例中的解释可以帮助模型学习新任务<sup>[[6](#ref6)]</sup>，保留先前的对话也可能改善或损害后续表现<sup>[[7](#ref7)]</sup>。本文把这两条思路结合起来。我们沿用在推理中途截取文本的办法，将评价对象从原题扩展到模型当时还未见过的问题。

<a name="example"></a>

## 三 同一结论的两种证明

从字母 `A` 出发，允许在串中任意位置使用以下两条双向改写规则。

- `A ↔ BBBB`
- `B ↔ AAAA`

目标串 `ABBBA` 不可推导。只看**长度**就够了。每次改写使串长增减 3，从 1 出发无法到达 5。

再看**字母数之差**。用 A 的个数减去 B 的个数。把一个 A 换成四个 B，少了一个 A，又多了四个 B，差就减少 5。其余改写同理，每一步都使这个差增减 5。从初始值 1 出发，无法到达目标值 −1。

在目标串末尾添上 `BA`，得到 `ABBBABA`。长度变成 7，第一个证明已无法排除它。字母数之差仍为 −1，第二个证明依然成立。

第二个证明没有改变原题的答案，却顺带解决了下一题。

<a name="experiment"></a>

## 四 多阶段分叉追问

实验使用 Qwen3-8B 和 ContractNLI<sup>[[8](#ref8)]</sup>。每份保密协议有 17 个待判断的命题。预先选定一道原题和两道追问，模型依据协议，将每个命题判为“蕴含”“矛盾”或“未提及”。

**一次自然推理。** 先让模型直接判断原题。只纳入第 0 步答对的原题，后来改错也保留。在独立上下文中，只给模型协议和原题，让它自然推理一次。模型看不到先前的答案、标准答案或任何追问。

**三次分叉。** 沿同一段推理，分别保留零句、前半段和全文。中点取最接近词元总数一半的句末，终点不附最终答复。在各时点，将协议、原题和已有推理复制三份，分别判断原题、追问甲和追问乙。各分支独立作答，只输出标签，解码设置相同，回答不写回原推理。第 0 步的原题判断直接沿用入组结果。

**同一份协议，三个时点**（ContractNLI · 181 号协议）

- **原题**　接收方只能为约定目的使用保密信息。

| 时点 | 可见推理 |
| --- | --- |
| t₀ 开始前 | 尚无推理文字，只有协议原文和原题。 |
| t₁ 中途 | 第 2.1.2 条规定，保密信息只能用于约定目的。 |
| t₂ 结束时 | 第 2.1.2 条规定，保密信息只能用于约定目的。第 2.1.3 条进一步规定，只有为此需要知情的员工才能接触这些信息。 |

- **追问甲**　接收方可向某些员工披露保密信息。
- **追问乙**　接收方可向某些第三方披露保密信息。

命题据原数据简译，推理为手写示例。三个时点分别可见零句、第一句和两句推理。甲为蕴含，乙为矛盾。

**取样**　两道追问一项为蕴含，一项为矛盾，至少一项与原题共享标注证据。官方测试集 123 份协议中，107 份符合条件。按命题编号排序后以固定种子（128）每份随机抽一组，入组数量由原题初答决定。若无内部句界，中点与起点重合。

### 追问准确率随推理进程的变化

三个时点使用同一批协议。两道追问分别计分，追问准确率等于答对题数除以追问总数。**主要比较终点与起点之差**，按协议配对重抽样估计 95% 置信区间。中点显示变化何时出现，原题准确率用于检查答案的稳定性。

**研究假设示意**（尚无实测数据）

原题与追问准确率的假设走势。原题准确率在三个时点保持不变，追问准确率逐步提高。这是待检验的趋势，未使用实测数据。

若原题答案保持正确，追问准确率却继续上升，那么在原题答对时停止推理，就会损失一部分后续收益。若追问准确率持平或下降，则未观察到这种净收益。

这里的“已知”只指模型在生成推理前已能答对。“未见”指生成这段推理时尚未展示追问。结论限于同一份协议、先前推理文字仍可见的情形。

> 所谓“事后”，总是相对于某个问题而言的。

<a name="references"></a>

## 参考文献

1. <a name="ref1"></a>Lanham, T., et al. (2023). [Measuring Faithfulness in Chain-of-Thought Reasoning](https://arxiv.org/abs/2307.13702).
2. <a name="ref2"></a>Datta, A., et al. (2026). [Large Language Models Decide Early and Explain Later](https://arxiv.org/abs/2604.22266).
3. <a name="ref3"></a>Turpin, M., Michael, J., Perez, E., & Bowman, S. R. (2023). [Language Models Don't Always Say What They Think: Unfaithful Explanations in Chain-of-Thought Prompting](https://arxiv.org/abs/2305.04388).
4. <a name="ref4"></a>Chen, X., et al. (2024). [Do NOT Think That Much for 2+3=? On the Overthinking of o1-Like LLMs](https://arxiv.org/abs/2412.21187).
5. <a name="ref5"></a>Liu, X., & Wang, L. (2025). [Answer Convergence as a Signal for Early Stopping in Reasoning](https://aclanthology.org/2025.emnlp-main.904/). EMNLP.
6. <a name="ref6"></a>Lampinen, A., et al. (2022). [Can language models learn from explanations in context?](https://aclanthology.org/2022.findings-emnlp.38/) Findings of EMNLP.
7. <a name="ref7"></a>He, J., et al. (2026). [Can Computation from Earlier Problems Help LLMs Solve New Ones?](https://arxiv.org/abs/2609.39394) arXiv:2609.39394.
8. <a name="ref8"></a>Koreeda, Y., & Manning, C. D. (2021). [ContractNLI: A Dataset for Document-level Natural Language Inference for Contracts](https://aclanthology.org/2021.findings-emnlp.164/). Findings of EMNLP. [官方数据与标注说明](https://stanfordnlp.github.io/contract-nli/).
