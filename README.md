# project-lab：个人项目研究实验室

面向成哥的个人技术项目研究工作区。用于系统性研究在 GitHub、X 等渠道发现的开源项目与技术方案，通过**源码阅读、最小复现和受控实验**沉淀长期可迁移的技术能力。

- **GitHub 仓库**：`https://github.com/PyCodeGuru/project-lab`
- **快捷导航**：[项目状态索引（INDEX.md）](./INDEX.md) · [候选灵感箱（inbox/ideas.md）](./inbox/ideas.md) · [跨项目原理库（knowledge/principles.md）](./knowledge/principles.md) · [多端同步指南（docs/sync.md）](./docs/sync.md) · [协作规范（GUIDELINES.md）](./GUIDELINES.md)

---

## 1. 最短使用方式（自然语言 / 语音直接驱动）

日常在 `project-lab` 工作区中**无需手动输入命令行**，直接用自然语言或语音告诉助手意图，助手会自动读写记录并调用 `scripts/` 下的脚本（非固定口令，表达清楚意图即可）：

### 日常高频对话示例

- **收集线索**：`“收集一下这个项目 https://github.com/... ，我想看它怎么实现零拷贝的”`
  → 助手读取来源并记入 [inbox/ideas.md](./inbox/ideas.md)（无法访问时标记未核实），不安装、不运行、不立项、不同步。
- **立项开始**：`“开始研究这个项目”`
  → 助手先检查当前是否有 `进行中` 项目及远端更新，协助收敛唯一核心问题与成功标准，确认后自动调用 `scripts/new_project.py` 建项。
- **跨会话续接**：`“继续研究”` 或 `“接着上次做”`
  → 助手从 [INDEX.md](./INDEX.md) 定位当前项目并读取项目 `README.md` 接续面板，简短恢复“核心问题 + 上次结果 + 下一步”后直接推进。
- **切换协作模式**：
  - `“带我学 / 一步一步讲”` → **教练模式**（新会话默认，每次一步，含目的、动作、预期结果与判据）。
  - `“你来执行 / 自动完成本阶段”` → **代办模式**（连续完成本阶段已授权的本地工作，遇敏感/系统变更/超范围决策即停）。
- **本地保存（不推送）**：`“保存进度”` 或 `“今天先到这里”`
  → 助手更新项目文档与 [INDEX.md](./INDEX.md) 落盘保存，**不执行 Git 提交和远端推送**。
- **结束并同步到 GitHub**：`“结束并同步”` 或 `“把学习记录同步到 GitHub”`
  → 助手先整理好本地记录，再调用 `scripts/sync.py finish` 完成检查、提交、推送并核验远端 SHA。
- **暂停或结项**：`“暂停这个项目”` / `“完成这个项目”`
  → 助手记录暂停恢复入口，或核验四项完成标准后归档 `retrospective.md` 与 [knowledge/principles.md](./knowledge/principles.md)（默认仅保存本地，不自动推送）。

<details>
<summary>底层脚本命令参考（由助手自动调用，也可在 project-lab 目录下手动运行）</summary>

```bash
# 刷新远端并在干净可快进时更新本地分支
python3 scripts/sync.py start

# 初始化新研究项目骨架（仅限小写英文字母、数字和中划线）
python3 scripts/new_project.py <project-slug>

# 查看本地与远端状态
python3 scripts/sync.py status

# 白名单暂存、敏感扫描、提交、推送并核对远端 SHA
python3 scripts/sync.py finish --message "docs(<project-slug>): 更新实验结论与下一步计划"
```

</details>

> **规则加载说明**：
> - 本目录已提供 Antigravity 工作区最小规则入口 [AGENTS.md](./AGENTS.md)，引用了 [GUIDELINES.md](./GUIDELINES.md)。直接以 `project-lab` 作为工作区根目录打开时，规则会自动加载。
> - 若从上级父目录打开会话，Antigravity 不会自动向下扫描子目录规则；此时每次新会话开始请先说一句“先读 `project-lab` 规则并继续研究”。

---

## 2. 目录职责

```text
project-lab/
├── README.md                 # 实验室总览、自然语言用法、研究流程与同步边界
├── GUIDELINES.md             # 核心原则、自然语言意图规约、接续与安全边界
├── AGENTS.md                 # Antigravity 最小规则入口（指向 GUIDELINES.md）
├── INDEX.md                  # 全局项目状态入口（最多一个“进行中”）
├── .gitignore                # Git 忽略规则（隔离上游源码、凭据与大型产物）
├── docs/
│   └── sync.md               # Mac / iPhone / 公司电脑多端协作与异常处理指南
├── inbox/
│   └── ideas.md              # 候选项目收集箱与三项筛选准则（iPhone 优先写入处）
├── templates/
│   └── project/              # 单项目标准模板（由 new_project.py 复制）
│       ├── README.md         # 项目跨会话接续入口：核心问题、阶段、证据位置与下一步
│       ├── research.md       # 源码与机制研究：最小运行、数据/控制流、证据表
│       ├── experiments.md    # 受控实验记录：假设、单变量、命令、结果与证据
│       ├── retrospective.md  # 总结复盘：机制重述、纠偏、可迁移知识与自测题
│       ├── upstream/         # 预留目录：存放克隆的上游仓库源码（仅本地保留）
│       └── lab/              # 个人实验区：原创最小实验、回归用例与小型结果
├── projects/                 # 实际研究项目目录（projects/<project-slug>/）
├── knowledge/
│   └── principles.md         # 跨项目可复用技术原理、最小示例与常见坑
└── scripts/
    ├── new_project.py        # 新项目目录与索引初始化脚本（Python 标准库）
    └── sync.py               # 安全状态检查、快进拉取与受控提交推送脚本（Python 标准库）
```

---

## 3. 同步范围与公开仓库说明

当前采用单主仓库管理多个研究课题，成熟孵化的软件项目后续再独立拆仓。详细多端流程见 [docs/sync.md](./docs/sync.md)。

- **同步到 GitHub 的内容**（仅在明确发出“结束并同步”指令、提交并成功推送后同步）：
  - 根目录文档、`docs/`、[inbox/ideas.md](./inbox/ideas.md)、[knowledge/principles.md](./knowledge/principles.md)、`templates/`、`scripts/`；
  - `projects/<project-slug>/` 下的研究 Markdown 文档、`lab/` 下的原创最小实验代码、小型测试、锁文件、脱敏配置示例（如 `.env.example`）及必要的 `.gitkeep` 占位文件。
- **仅保留在本地、不同步的内容**：
  - 仅执行“保存进度”尚未提交推送的本地修改；
  - `projects/*/upstream/` 下克隆的第三方上游源码仓库；
  - 本地虚拟环境（`.venv/`）、依赖目录、构建缓存；
  - `.env`、密钥、证书、Token 等任何本地凭据；
  - `projects/*/lab/output_large/`、`projects/*/lab/data_raw/` 等大型实验数据、模型权重与仿真波形产物。
- **版权与许可证说明**：“仓库公开可见（Public）”与“授予开源许可（Open Source License）”是两件事。本仓库公开仅用于个人多端查阅与学习沉淀；未附带开源许可证前默认保留权利，且绝不为第三方内容或原创内容自动添加开源许可证。

---

## 4. 标准研究流程

同时只深入推进**一个**“进行中”项目，每个项目只回答**一个**核心问题：

1. **收集（Collect）**：在 [inbox/ideas.md](./inbox/ideas.md) 记录候选链接、吸引原因与初步想验证的问题（iPhone 端随时收集，Mac 端在新会话首次写入前自动通过 `sync.py start` 拉取）。
2. **筛选（Screen）**：对照三项准则（长期目标相关性、一周内可做最小实验、有明确可验证问题）做取舍；通过后由助手调用 `scripts/new_project.py` 建项，并在 [INDEX.md](./INDEX.md) 将唯一当前项目设为 `进行中`。
3. **复现（Reproduce）**：将上游代码克隆至该项目 `upstream/`，固定 commit SHA 或 tag；在 `lab/` 或受控环境中跑通最小示例，如实记录环境与输出到 `research.md`。
4. **理解（Understand）**：顺着最小运行入口梳理核心数据流/控制流，定位关键文件路径与符号名，在 `research.md` 证据表中严格区分“来源声称 / 源码确认 / 实验验证 / 尚未确认”。
5. **实验（Experiment）**：围绕核心问题设计受控实验（固定条件、每次只改一个主要变量），覆盖必要的正常、异常或边界场景，将命令、判据与证据记录到 `experiments.md`。
6. **总结（Synthesize）**：在 `retrospective.md` 用自己的话重述核心机制、记录认知纠偏与适用边界；将跨项目可复用规律提炼至 [knowledge/principles.md](./knowledge/principles.md)，更新 [INDEX.md](./INDEX.md) 状态后按需下达“结束并同步”归档上云。

---

## 5. 建议节奏（每周 3–5 小时）

保持轻量、可持续的单线程节奏，避免战线拉长导致上下文丢失：

- **筛选与立项（约 0.5 小时）**：从 [inbox/ideas.md](./inbox/ideas.md) 选定一个项目，收敛出**唯一核心问题**、停止条件与时间预算。
- **最小复现（约 1.0 小时）**：固定上游版本，跑通最小闭环，确认输入输出基线；若 1 小时内环境严重受阻，评估是否触发停止条件或缩小复现范围。
- **源码追踪（约 1.0–1.5 小时）**：只读与核心问题直接相关的调用链，绘制数据流/控制流并填写源码确认证据，不陷入无关枝节。
- **单变量实验（约 1.0–1.5 小时）**：改变一个关键参数、输入边界或实现分支，对比预期与实测结果，固化复现命令。
- **复盘与沉淀（约 0.5 小时）**：完成 `retrospective.md` 自测问题，提炼跨项目知识到 [knowledge/principles.md](./knowledge/principles.md)，更新看板并同步归档。

---

## 6. 项目完成标准

一个项目标记为 `已完成` 前，必须同时满足以下四项标准：

1. **可复现**：他人（或数月后的自己）仅凭项目目录下的记录即可重现最小运行与关键实验。
2. **可解释**：我能够脱离原文档、用自己的话清晰解释核心机制与关键调用链。
3. **有实验支撑**：至少完成一个直接验证核心问题的受控实验，留有真实输出与证据定位。
4. **边界清晰**：明确说明该方案的适用条件、不适用场景及关键工程局限。
