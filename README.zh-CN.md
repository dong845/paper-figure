<p align="center"><img src="docs/readme/banner.png" alt="paper-figure：输入方法章节，输出可直接投稿、完全可编辑的方法图" width="100%"></p>

<p align="center"><b>为 AI 论文画方法图：内容和论文逐字一致，按已发表论文的标准来画，<br>并且每一个小格子都能在 draw.io 里继续编辑。</b></p>

<p align="center">一个 Claude Code skill · <a href="README.md">English</a> · <b>中文</b></p>

---

方法图是审稿人最先看的东西，却往往是作者最后才有时间做的事。paper-figure 和你一起画：

1. **读方法章节**（有代码也会读代码）。
2. **研究同类方法的优秀论文图**：看这类方法在领域里最好的图是怎么画的。
3. **出三种构图供你挑选**：由图像模型生成三种不同的构图草图。
4. **重建为原生 draw.io 图**：把你选中的那张画成原生 draw.io，每个标签、每条线、每个运算符都和论文核对过。
5. **交付**：`fig.drawio`、300 dpi PNG、矢量 PDF 和一段图注草稿。

像跟合作者说话一样提需求就行：

> *"帮我画论文的方法图，草稿在 main.tex，代码在 ./model，投 CVPR。"*
>
> *"Draw the method figure for my paper. The draft is `paper/`, we're submitting to CVPR."*

## 示例

下面每张图都根据一篇近期论文的方法章节画出。之后对照论文逐条核对，查出了一些错误，这里展示的是改正后的版本（2026-12-22）；这道核对现在是每次完整运行的固定步骤。它们的[场景文件](bench/scenes)由测试带着全部构建检查重新构建。每个方块、标签和线都是 draw.io 形状，可以移动、改色、改字。

<p align="center"><img src="docs/readme/gallery-instantprotect.png" alt="paper-figure 画的 InstantProtect 方法图" width="100%"></p>
<p align="center"><sub><b>InstantProtect</b>，基于扩散模型的人脸隐私保护（<a href="https://arxiv.org/abs/2612.27171">arXiv 2612.27171</a>）。先是总览，再把两个引导模块分别在各自的面板里逐步展开。两张人脸是生成的示意图，人脸掩码和注意力图是示意图；受保护的人脸是方法的输出，只用图标表示。</sub></p>

<p align="center"><img src="docs/readme/gallery-udela.png" alt="paper-figure 画的 UDeLA 方法图" width="100%"></p>
<p align="center"><sub><b>UDeLA</b>，外观变化（如肿瘤）下的脑 MRI 配准（<a href="https://arxiv.org/abs/2612.24865">arXiv 2612.24865</a>）。不确定性引导对应的各个步骤按顺序画出，下方是训练图像对的合成。MR 切片是生成的示意图；概率图、排除场和形变后的切片都由它们计算得到。</sub></p>

<p align="center"><img src="docs/readme/gallery-eado.png" alt="paper-figure 画的 EADO 方法图" width="100%"></p>
<p align="center"><sub><b>EADO</b>，MRI 重建（<a href="https://arxiv.org/abs/2611.35147">arXiv 2611.35147</a>）。所有 MR 图像都由一张真实的 IXI 切片加上模拟的掩码和线圈计算得到（x<sup>t</sup> 和 g<sup>t</sup> 取自第一个 stage）；边目标图为示意图，不展示重建结果。</sub></p>

## 每一部分都能编辑

<p align="center"><img src="docs/readme/editable.gif" alt="在 draw.io 里编辑 InstantProtect 图的一个面板：给单个小格改色、给整个面板换配色、改两处文字" width="100%"></p>

图像模型能画出很漂亮的图，但 PNG 没法编辑。paper-figure 保留草图的构图和配色，再用 draw.io **原生地重画一遍**：

- 特征块一格一格地画；
- 帧堆叠一页一页地画；
- 冻结和微调的模块用模块内部的原生图标标出；
- 每个运算符、每条图例、每条连线都是真正的 draw.io 形状，连线挂在方框上。

只有真实数据保留为图片：你的输入图像、示例输出，或标明为示意的替代图。上面的动图由 InstantProtect 图 (b) 面板每次编辑前后的真实 draw.io 导出组成。

## 工作流程

<p align="center"><img src="docs/readme/pipeline.png" alt="流程：读材料、参考图、取舍与预算、构图草图、核对、重建、评审、交付" width="100%"></p>
<p align="center"><sub>这张流程图本身也是 paper-figure 画的：先生成一张构图草图，再重建为原生 draw.io。</sub></p>

1. **读材料。** 草稿分析员读方法章节（LaTeX、PDF、Word、Markdown），把每个组件、数据流和损失连同经过核实的原文引文记录下来。当架构需要靠代码来说明时，代码分析员也会参与。论文和代码不一致的地方（只有一方有的组件、只在某个开关打开时才走的数据流），会逐条列出双方证据，画图前必须逐条定论；论文本身说不清的，由你决定。随后，一位只看论文的核对员逐条判定这份理解：每个部件的输入和运算、每条公式、哪些参数参与训练。没有错误之后才开始设计。
2. **参考图。** 参考图分两类，两类都由你挑选：
    - **内容参考**：最相近方法的图，按方法而不是按话题匹配。来源是收录 **24 个研究方向、518 张顶会顶刊标注图**的知识库，加上实时检索。
    - **风格参考**：领域里设计得最好的图，附实测配色。

3. **取舍与预算。** 动手画之前先决定图里不画什么：
    - 把内容分成主线、贡献、细节三层；
    - 文字量参照同类已发表图的实测分布来定。

    一张清爽的总览图，胜过试图装下整个方法的图。

4. **构图草图。** Codex 生成三种真正不同的构图，每种采用一张选定风格参考的具体样式。另一位独立评审先冷读对比三张：哪张最快让人读懂贡献，每张还需要怎么改。**由你挑一张**，评审对它提的每条修改都要么采纳、要么写明不采纳的理由。
5. **核对。** 草图出自一个不了解你方法的模型。每个标签、每条箭头都要追回论文原文，拼写错误、凭空添加的部分、连错的机制都列出来，留给重建时改正。
6. **重建。** 把选中的草图按投稿会议的打印宽度重建为原生 draw.io 图：
    - 颜色从草图采样，文字来自你的论文；
    - 所有结构都画成形状；
    - 事实门检查画出来的内容是否就是论文所说的；
    - 每个运算符都要引用它的公式；
    - 先逐条对照公式审计，再做设计上的调整；
    - 60 多项构建检查，覆盖三类问题：论文没有说过的内容（多出来的连线、缺了输入的损失）；会让读者误解的地方（名称不一致的跳转标签、图例没解释的标记、字体样式不对的符号）；印出来不好看或看不清的地方（线穿过文字或扎进角落、空面板、近黑色填充、低于 7 pt 的字、同级元素字号不一致）。

7. **评审。** 一位独立评审读图、对照论文核查并打分；它看不到画图过程中的推理。第 1 步的核对员再逐条判定图上每个方框、标签、运算符**说了什么**，以及图注的每一句话。之后做一轮修正构建，改动过的内容重新判定。
8. **交付。** 交付图和一份报告：画了什么、省略了什么以及原因、用了哪些参考，以及图注草稿。图还会按投稿会议的栏宽排进一页带正文的版面，在版面里再检查一遍。

交互模式下，它会在三处停下来让你决定：选参考图、选构图、确认交付。自动模式下，它采用默认选项并记录理由。

## 为什么可以信任这张图

- **每个元素都有出处。** 组件、箭头、损失都附有方法原文的引文，或代码的 `file:line`。检查是双向的：论文说的必须画出来，画出来的每条线也必须是论文说过的数据流。只有写明理由、并说明读者在哪里能看到时，才允许省略一条事实；每一处省略都会给你看。
- **不只查连线，也查图上说的话。** 公式里是求和、方框里却写成求平均，或者标签多交给下游一个它并不使用的量：这类图每条线都连对了，内容仍然是错的。每一条这样的陈述，都要由只读过论文的核对员给出判定并附原文；判为错误的，不能交付。
- **运算符依据公式画，而不是照搬草图。** 把加权混合画成普通求和、把停止梯度画成实线，这类错误都会被发现：每个运算符都带着它的公式，审计会逐一比对。
- **每种标记只有一个含义。** 图例解释每个运算符符号、每种线型和每种状态标记。冻结、部分微调、无参数的模块彼此区分开；不加标记就表示可训练。
- **图片诚实。** 绝不编造结果、样例或数字。生成的图片一律标为示意，图注也会注明。MR 图像（k 空间、采样掩码、混叠图像、点扩散函数、误差图、线圈图像）用 `paperfig mri` 从真实图像计算得到，图注写明哪些部分是模拟的。
- **先看投稿处对 AI 图片的规定。** 动手画之前，它会引用投稿会议或期刊关于 AI 生成图片的原文，并注明出自哪个页面。不允许生成图片的，图里留有生成图片就不能交付；要求披露的，报告里会写好披露草稿。还没有人读过政策页面的（例如 ICCV、IJCAI），它会直接说明，不会去猜，需要你自己核对。

## 你会得到什么

| 文件 | 内容 |
|---|---|
| `fig.drawio` | 可编辑的图：原生形状，容器随内容一起移动，箭头挂在方框上 |
| `fig.png` | 按投稿会议的栏宽或版心宽度，300 dpi |
| `fig.pdf` | 矢量，单页，按栏宽设定尺寸，不含 Type 3 字体，可直接 `\includegraphics` |
| `report.md` | 图的说明、省略项及理由、参考图、评审轮次、遗留问题、图注草稿 |
| `compare.png` | 选中的构图草图与最终图的对比 |
| `figure.tex`、`page.png` | 按投稿会议栏宽写好、带图注的 LaTeX 图环境，以及编译出来的那一页（需要本机有 LaTeX） |
| `source/` | 场景文件、图片和事实清单，用它们可以重新生成同一张图 |

在 draw.io 里改过图？运行 `paperfig recheck fig.drawio --run RUN`，它会列出改了什么，并把改后的文件重新对照论文检查一遍。

## 快速开始

**环境要求：**

- Claude Code；
- Python ≥ 3.10，以及 `Pillow`、`jsonschema`、`pypdf`、`numpy`、`scipy`；
- [poppler](https://poppler.freedesktop.org/)（`brew install poppler` / `apt install poppler-utils`）；
- 用于导出的 [draw.io 桌面版](https://www.drawio.com)（无界面的 Linux 用 `xvfb-run`）；
- 生成构图草图需要 [Codex CLI](https://github.com/openai/codex)，并用包含图像生成的 ChatGPT 套餐登录。没有它时，skill 会改用内置的排版引擎。

```bash
git clone https://github.com/dong845/paper-figure ~/.claude/skills/paper-figure
pip install Pillow jsonschema pypdf numpy scipy
PYTHONPATH=~/.claude/skills/paper-figure python3 -m paperfig doctor   # 检查以上所有依赖
codex login status                                                    # 构图草图使用你的 ChatGPT 套餐
```

**也可以作为 Claude Code 插件安装**（Claude Code 2.1.275 及以上），上面的环境要求同样适用：

```
/plugin install paper-figure --marketplace dong845/paper-figure
```

然后直接在 Claude Code 里要图。像 *"把这个仓库的架构画成图"*、*"给我们的 NeurIPS 投稿做一张 teaser 图"*、*"把这个模块画成细节图"* 这样的请求都会触发这个 skill。开始前它会先问清楚：投稿会议、图的类型、你希望参照的图，以及要展示的真实图像。

## 适用范围与限制

- **只画方法类的图**：总览图、teaser、模块细节图；还能按 JCB 公布的尺寸、字号和字体要求画**图文摘要**（graphical abstract），以及综述论文的**分类树**和**时间线**。Elsevier 旗下期刊（包括 Cell Press）禁止用通用 AI 工具制作图文摘要，遇到这些期刊它会停下来，除非你有编辑的书面许可。综述类的图根据一份结构化描述排版：每个名称、年份和类别都对照你的草稿和 .bib 核对过，从不交给图像模型画。不画实验结果图。
- **成本**：完整跑一次约半小时，各个子代理（分析员、参考检索、评审）合计消耗几十万 token；两次逐条核对各再加约 10 万 token、2–3 分钟；另外用你的 ChatGPT 套餐生成三张 Codex 草图，从不调用付费 API。画常规的模块图或架构图时可以用**快速模式**：不派参考检索、草图评审和独立评审，也不单独核对对方法的理解，只生成两张草图；对图本身的检查一项不少。
- **图片**：构图草图里的图片是生成的。最终图里的数据图片来自你的文件、一张许可证允许复用的数据集样本，或标明为示意的替代图。
- **导出**需要 draw.io 桌面版。本项目在 macOS 上开发；在 Linux 上，用 `xvfb-run` 运行 draw.io。
- **参考图**只在运行过程中研究，不会随项目分发，也不会存入本仓库。

## 致谢

- 示例中的 MR 图像来自 [IXI 数据集](https://brain-development.org/ixi-dataset/)（CC BY-SA 3.0）；`docs/readme/gallery-eado.png` 和 `bench/scenes/eado` 中的 MR 图像以相同许可证共享。
- 图标来自 [Lucide](https://lucide.dev)（ISC 许可）。
- 顶部横幅和动图由上面的 UDeLA 和 InstantProtect 场景生成（[`docs/readme/src/build.py`](docs/readme/src/build.py)）。本页所有的图都由 paper-figure 绘制。

## 许可证

[Apache-2.0](LICENSE)。`docs/readme/gallery-eado.png` 和 `bench/scenes/eado` 含 IXI 衍生图像，采用 CC BY-SA 3.0。
