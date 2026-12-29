<p align="center"><img src="docs/readme/banner.zh.png" alt="放入方法章节，得到可直接投稿的方法图：paper-figure 画的机器人世界模型图" width="100%"></p>

<p align="center"><a href="README.md">English</a> · <b>中文</b></p>

<p align="center">
  <a href="LICENSE"><img alt="许可证：Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-2f55b0"></a>
  <img alt="Claude Code skill" src="https://img.shields.io/badge/Claude_Code-skill-5b5bd6">
  <img alt="输出：原生 draw.io、PDF、PNG" src="https://img.shields.io/badge/output-draw.io_·_PDF_·_PNG-1d7a4f">
</p>

**paper-figure 替你画论文的方法图。** 给它方法章节，有代码也可以一起给。它先出三种设计让你挑，再把你选中的那张用 draw.io 原生形状重画一遍，每一处都能编辑，并对照论文核对图上说的每一句话。

```bash
npx skills add dong845/paper-figure
```

装好后，像跟合作者说话一样告诉 Claude Code：

> *帮我画论文的方法图，草稿在 `main.tex`，代码在 `./model`，投 CVPR。*

它会先问清投哪个会议、想参考哪些图、有没有真实图像要放进去。

## 每一处都能编辑

<p align="center"><img src="docs/readme/editable.zh.gif" alt="在 draw.io 里编辑一张图：拖动一个部件，连线跟着走；给单个小格改色；给面板换配色；改两处文字" width="100%"></p>

PNG 里的错字没法改。这里的每个小格、标签、运算符和连线都是真正的 draw.io 形状，连线挂在方框上。只有输入图像这类数据图片仍是图片。

## 图上说的，就是论文说的

<p align="center"><img src="docs/readme/checked.zh.png" alt="图像模型的草图和交付的图对照：草图里三处接错的地方，以及改正后的同一位置" width="100%"></p>

图像模型能把它并不理解的方法画得很漂亮。所以在交给你之前，会有一个只读过你论文的独立 agent，逐条判定图上的每个说法：每条箭头、每个运算符、每个数量，还有图注的每句话。只要有一条和论文矛盾，就不能交付。

<sub>取自 TRACE（<a href="https://arxiv.org/abs/2612.39051">arXiv 2612.39051</a>）的真实运行，完整的图见下方示例。</sub>

## 示例

paper-figure 为近期 arXiv 论文画的图，不是作者的原图。点开可看大图。

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/readme/gallery-swiftwam.png"><img src="docs/readme/gallery-swiftwam.png" alt="SwiftWAM 方法图" width="100%"></a><br>
      <b>机器人</b> · SwiftWAM，用于操作任务的滚动世界模型（<a href="https://arxiv.org/abs/2612.29342">2612.29342</a>）</td>
    <td width="50%" valign="top"><a href="docs/readme/gallery-skillweave.png"><img src="docs/readme/gallery-skillweave.png" alt="SkillWeave 方法图" width="100%"></a><br>
      <b>大模型智能体</b> · SkillWeave，从对话反馈中学习技能（<a href="https://arxiv.org/abs/2612.41207">2612.41207</a>）</td>
  </tr>
  <tr>
    <td valign="top"><a href="docs/readme/gallery-trace-eeg.png"><img src="docs/readme/gallery-trace-eeg.png" alt="TRACE 方法图" width="100%"></a><br>
      <b>脑信号解码</b> · TRACE，由脑电还原人看到的图像（<a href="https://arxiv.org/abs/2612.39051">2612.39051</a>）</td>
    <td valign="top"><a href="docs/readme/gallery-eado.png"><img src="docs/readme/gallery-eado.png" alt="EADO 方法图" width="100%"></a><br>
      <b>医学影像</b> · EADO，MRI 重建（<a href="https://arxiv.org/abs/2611.35147">2611.35147</a>）</td>
  </tr>
  <tr>
    <td valign="top"><a href="docs/readme/gallery-instantprotect.png"><img src="docs/readme/gallery-instantprotect.png" alt="InstantProtect 方法图" width="100%"></a><br>
      <b>扩散模型</b> · InstantProtect，人脸隐私保护（<a href="https://arxiv.org/abs/2612.27171">2612.27171</a>）</td>
    <td valign="top"><a href="docs/readme/gallery-focusme.png"><img src="docs/readme/gallery-focusme.png" alt="FocusMe 方法图" width="100%"></a><br>
      <b>语音</b> · FocusMe，用骨传导信号引导的语音增强（<a href="https://arxiv.org/abs/2612.34137">2612.34137</a>）</td>
  </tr>
</table>

<sub>机器人画面、脑电和 MR 切片是真实数据，其中 MR 的采样掩码和线圈是模拟的；人脸是生成的，语音是合成的，都只作示意；模块里的小图是示意图。没有编造任何方法的输出。<a href="#致谢">素材来源</a>。</sub>

它还能画 teaser、单个模块、图文摘要，以及综述论文的分类树和时间线。不画实验结果图。

## 工作流程

<p align="center"><img src="docs/readme/how.zh.png" alt="三步：读方法章节；从三张草图里挑一张；重画并核对，交付 draw.io、PDF、PNG 和报告" width="100%"></p>

1. **读论文。** 读方法章节，把每个部件和每条连接都连同论文原文记录下来。
2. **你来挑。** 先挑参考图，来源是 518 张标注过的顶会顶刊图和实时检索；再从三张草图里挑一张。
3. **重画。** 按投稿会议的打印宽度重画你选中的那张，用词、符号和数字都来自你的论文。
4. **核对。** 60 多项构建检查，对照论文的逐条核对，再加一次独立评审。

[完整流程，以及为什么可以信任结果](docs/how-it-works.zh-CN.md)

## 你会得到什么

| 文件 | 内容 |
|---|---|
| `fig.drawio` | 可编辑的图 |
| `fig.pdf`、`fig.png` | 矢量图和 300 dpi 图，尺寸为投稿会议的单栏或通栏宽度 |
| `figure.tex` | LaTeX 浮动体，附图注草稿 |
| `report.md` | 省略了什么、为什么，用了哪些参考图，还有哪些问题待定 |

在 draw.io 里改过图？`paperfig recheck` 会把改后的文件和论文再对照一遍。

## 环境要求

每次运行都会先检查你的电脑，缺什么会直接告诉你。

- **Claude Code**
- **[draw.io 桌面版](https://www.drawio.com)**，用于导出（无界面的 Linux 用 `xvfb-run`）
- **[poppler](https://poppler.freedesktop.org/)**：`brew install poppler` 或 `apt install poppler-utils`
- **[Codex CLI](https://github.com/openai/codex)**，用包含图像生成的 ChatGPT 套餐登录，三张草图由它生成。没有它时，改用内置的排版引擎画图。
- **Python 3.10 及以上**，以及五个包：

```bash
pip install Pillow jsonschema pypdf numpy scipy
```

完整跑一次约 45–55 分钟、约 130 万 token，另外用你的 ChatGPT 套餐生成三张图，从不调用付费 API。画常规的图可以要求用快速模式：两张草图，少几道评审，对图本身的检查一项不少。

<details>
<summary>其他安装方式</summary>

作为 Claude Code 插件（2.1.275 及以上）：

```
/plugin install paper-figure --marketplace dong845/paper-figure
```

用 git：

```bash
git clone https://github.com/dong845/paper-figure ~/.claude/skills/paper-figure
PYTHONPATH=~/.claude/skills/paper-figure python3 -m paperfig doctor   # 检查环境要求
codex login status                                                    # 草图用你的 ChatGPT 套餐生成
```

</details>

## 致谢

- 机器人画面：[LIBERO](https://libero-project.github.io)，CC BY 4.0，取自 [lerobot/libero_goal_image](https://huggingface.co/datasets/lerobot/libero_goal_image)，其中两帧经过裁剪。
- 脑电：[THINGS-EEG](https://osf.io/anp5v/)（Gifford 等，2022），CC BY 4.0。猎豹照片：[HAV0Xunderscore](https://commons.wikimedia.org/wiki/File:Young_Cheetah_at_the_Cincinnati_Zoo.png)，CC0。
- MR 图像：由 [IXI 数据集](https://brain-development.org/ixi-dataset/)的一张切片计算得到，CC BY-SA 3.0。
- 图标：[Lucide](https://lucide.dev)，ISC。
- 示例里的每张图都能从它的[场景文件](bench/scenes)重新构建；其余图片由 [`docs/readme/src/build.py`](docs/readme/src/build.py) 生成。

## 许可证

[Apache-2.0](LICENSE)。`docs/readme/gallery-eado.png` 和 `bench/scenes/eado` 含有由 IXI 数据得到的图像，以 CC BY-SA 3.0 共享。
