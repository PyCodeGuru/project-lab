# 多端协作与 GitHub 同步指南（Sync Guide）

本文档定义 `project-lab` 在 **Mac、iPhone、公司电脑** 三端之间的职责边界、自然语言与底层脚本同步流程及异常处理规范。当前采用**单一主仓库（`PyCodeGuru/project-lab`）**集中管理多个研究项目；当某个实验孵化为成熟的独立软件项目时，再人工评估独立拆仓。

---

## 1. 三端职责与分工

| 终端 | 核心定位 | 允许的操作 | 明确禁止 / 边界 |
| :--- | :--- | :--- | :--- |
| **Mac** | 主力开发、实验与源码研究 | 通过自然语言驱动助手读写笔记、克隆上游到 `upstream/`、编写 `lab/` 实验、调用 `scripts/sync.py` 同步 | 不强制推送、不自动覆盖未提交工作、不写入敏感数据 |
| **iPhone** | 碎片阅读、线索收集与轻量笔记 | 通过 GitHub App 或 Safari 阅读仓库文档；用网页端进行小型 Markdown 修改 | 收集新线索**优先只写 [`../inbox/ideas.md`](../inbox/ideas.md)**；避免与 Mac 未推送的同一文件并发编辑 |
| **公司电脑** | 合规前提下的公开资料只读查阅 | 在符合公司政策的前提下，用浏览器**只读查看**公开的个人学习笔记 | **不配置个人 Git 凭据/Token/SSH Key**，不克隆、不下载、不运行项目，严禁混入任何公司内部信息 |

---

## 2. Mac 日常研究工作流（自然语言驱动 + 底层脚本）

在 Antigravity 中开展研究时无需手动敲脚本，直接用自然语言表达意图，助手会在后台调用下列以 `project-lab` 为工作目录的脚本（详细意图约定见 [`../GUIDELINES.md`](../GUIDELINES.md)）：

### 2.1 开始或继续研究时（如说：“继续研究” / “开始研究这个项目”）

1. **新会话首次写入或实验前自动检查远端**：助手自动调用：
   ```bash
   python3 scripts/sync.py start
   ```
   - `start` 会刷新远端引用，并**仅在本地工作区干净且可快进（Fast-Forward）时**更新当前分支；同一会话内后续对话不必每条消息重复拉取。
   - 若 `start` 因本地有未提交修改且远端领先、或分支分叉而停止，助手会**保留现场**，不擅自合并或清理，此时仍可继续做源码解释或只读分析。
2. **离线状态快速查看**：
   ```bash
   python3 scripts/sync.py status
   ```
   - 注意：未加 `--fetch` 时，远端领先/落后计数基于本地缓存引用，输出会明确标记状态可能过时。
3. **恢复上下文**：助手通过 [`../INDEX.md`](../INDEX.md) 与目标项目 `README.md` 的接续面板恢复核心问题、上次结果与下一步动作。

### 2.2 本地保存 vs 结束并同步到 GitHub

严格区分**仅本地落盘**与**提交推送远端**两种动作：

1. **仅本地保存（如说：“保存进度” / “今天先到这里”）**：
   - 助手只更新项目 `README.md`（接续面板）、`research.md`、`experiments.md` 与 [`../INDEX.md`](../INDEX.md) 落盘保存。
   - **不执行 `git commit`，也不推送远端**。
2. **明确授权同步（如说：“结束并同步” / “把学习记录同步到 GitHub”）**：
   - 助手先整理并保存本地文档，再根据真实 `git diff` 生成准确提交说明并调用：
     ```bash
     python3 scripts/sync.py finish --message "docs(project-slug): 记录最小复现结果与下一步实验"
     ```
   - `finish` 依次完成：刷新远端状态 → 拦截范围外已暂存文件 → 限定白名单暂存 → 打印差异统计 → 基础敏感信息辅助扫描 → 本地 Commit → 推送远端 → **`git ls-remote` 实时核对远端分支 SHA 与本地 `HEAD` 一致**。
   - **汇报纪律**：只有远端 SHA 核验通过才汇报“GitHub 同步完成”；若中途停止或失败，助手会分别汇报**① 本地文件是否已保存、② 本地是否已提交（含 SHA）、③ 远端是否已更新**。

---

## 3. iPhone 阅读与收集规范

1. **阅读方式**：使用 **GitHub iOS App** 或 **Safari** 访问 `https://github.com/PyCodeGuru/project-lab`，查阅 [`../INDEX.md`](../INDEX.md)、`projects/<project-slug>/` 下的 Markdown 文档与 [`../knowledge/principles.md`](../knowledge/principles.md)。
2. **编辑方式**：移动端具体编辑入口以 GitHub App 或移动网页版的实际界面为准；对于小型 Markdown 补充，可直接使用网页编辑（Edit file）并提交至默认分支。
3. **防冲突纪律**：
   - 在手机端刷到 GitHub / X 候选项目时，**统一追加到 [`../inbox/ideas.md`](../inbox/ideas.md)**。
   - 若知道 Mac 上某个项目的 `research.md` 或 `experiments.md` 尚有未推送的本地改动，不要在手机端同时编辑该文件；回到 Mac 开启新会话时，助手会先通过 `sync.py start` 检查并拉取远端更新。

---

## 4. 公司电脑只读边界

1. 任何查阅行为均须严格遵守公司信息安全与合规政策。
2. 仅通过浏览器以**未登录或只读浏览**方式查看公开的学习笔记与原理总结。
3. **不要求、也不在公司电脑上配置个人 Git 账户凭据**，不执行 `git clone`、不下载脚本或运行实验代码，从物理流程上彻底隔离工作环境与个人研究仓库。

---

## 5. 同步范围与版权/许可证说明

### 5.1 GitHub 同步的内容 vs 仅保留本地的内容

- **纳入 Git 提交并同步到 GitHub 的内容**：
  - 根目录文档（`README.md`、`GUIDELINES.md`、`AGENTS.md`、`INDEX.md`、`.gitignore`）
  - 协作文档（`docs/`）、灵感箱（`inbox/`）、跨项目知识库（`knowledge/`）、模板（`templates/`）与辅助脚本（`scripts/`）
  - 各研究项目（`projects/<project-slug>/`）下的研究文档（`README.md`、`research.md`、`experiments.md`、`retrospective.md`）以及 `lab/` 下的原创最小实验代码、回归测试、锁文件和脱敏配置示例（如 `.env.example`）
  - 空目录保留占位文件（`.gitkeep`）
- **仅保留在 Mac 本地、绝不同步到 GitHub 的内容**：
  - GitHub 只同步**已 `git commit` 且 `git push` 成功**的文件；未提交修改不会自动上云。
  - 各项目 `upstream/` 下克隆的第三方上游源码及其自身 `.git` 历史。
  - 本地虚拟环境（`.venv/`）、第三方依赖（`node_modules/`）、编译与缓存产物。
  - 真实 `.env`、密钥、证书、Token 等任何本地凭据。
  - `projects/*/lab/output_large/`、`projects/*/lab/data_raw/` 及各类大型数据集、模型权重、仿真波形文件。

### 5.2 “公开可见”与“授予开源许可”是两件事

- 本仓库设置为 **Public（公开可见）**，目的是便于多端随时查阅个人研究记录与技术总结。
- **公开可见不等于授予开源许可**：根据版权默认原则，未显式附带开源许可证（`LICENSE`）的原创内容默认保留权利，并不自动授予他人复制、分发或商用许可。
- 严禁脚本或 AI 助手自动为第三方内容添加许可证，也不要擅自为原创内容挑选或生成开源许可证；未来若某个项目成熟拆仓并决定开源，由本人单独审慎选定许可证。

---

## 6. 异常与冲突场景判断及处理（保留工作优先）

**铁律**：任何情况下都**不使用**强制推送（`git push --force` / `--force-with-lease`）、自动硬重置覆盖（`git reset --hard`）、自动丢弃工作区修改（`git checkout -- .` / `git restore .`）或自动清理文件（`git clean -fd`）来“解决”问题。

### 场景 A：网络失败（无法连接 GitHub）
- **在 `start` 时失败**：远端未刷新，本地文件和分支完全不受影响。可继续离线开展研究，但尽量只改当前实验项目文件，避免修改手机端可能改过的 `inbox/ideas.md`。
- **在 `finish` 推送阶段失败**：若本地提交（Commit）已经生成而 `git push` 失败，`scripts/sync.py` 会**完整保留该本地提交**并报告未完成远端同步。待网络恢复后，再次对助手说“结束并同步”（或重新运行 `python3 scripts/sync.py finish --message "原提交说明"`），脚本检测到无新文件修改但存在未推送提交时，会在核实远端安全后直接补推并校验远端 SHA。

### 场景 B：远端领先（Remote Ahead）且本地工作区干净
- **判断**：`python3 scripts/sync.py status --fetch` 显示 `落后远端 N 个提交（behind N）`，且本地无未提交修改。
- **处理**：运行 `python3 scripts/sync.py start`，通过 `--ff-only` 安全快进同步。

### 场景 C：远端领先，且本地已有未提交修改
- **现象**：运行 `start` 或 `finish` 时，脚本自动停止并提示“远端包含本地尚未整合的提交”，同时**原样保留本地所有修改**。
- **判断与处理**：
  1. 查看远端究竟改了哪些文件：
     ```bash
     git diff --name-status HEAD..origin/main
     ```
  2. 查看本地改了哪些文件：
     ```bash
     git status
     ```
  3. 若两边修改的是**不同文件**（例如手机在远端改了 `inbox/ideas.md`，Mac 本地改了 `projects/foo/research.md`），可先将本地修改内容另存备份，或手动提交后执行一次显式非破坏性合并（`git merge origin/main`），核对无误后再推送。
  4. 若两边改了**同一个文件**，先将该文件的本地版本复制一份临时备份（防止误操作丢失），再人工比对整合两段笔记内容。

### 场景 D：分支分叉（Diverged：本地有未推送提交，远端也有新提交）
- **现象**：`status --fetch` 显示同时存在 `领先（ahead）` 与 `落后（behind）` 提交，`start` 和 `finish` 均会停止。
- **判断与处理**：
  1. 查看两侧提交历史与文件差异：
     ```bash
     git log --oneline --graph --decorate HEAD origin/main
     git diff --stat HEAD...origin/main
     ```
  2. 确认两侧提交都是需要保留的有效记录后，在工作区干净的前提下人工执行 `git merge origin/main`，如遇同一行冲突则手工编辑保留两边有效笔记、删除冲突标记并 `git commit`，最后再运行 `python3 scripts/sync.py finish --message "merge: 整合多端记录"` 推送并核验 SHA。
