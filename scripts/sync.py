#!/usr/bin/env python3
"""
project-lab 多端安全同步脚本（仅使用 Python 标准库）

子命令:
    python3 scripts/sync.py status [--fetch]
    python3 scripts/sync.py start
    python3 scripts/sync.py finish --message "提交说明"

安全原则:
    - 从脚本自身位置定位仓库根目录，不依赖调用者当前工作目录；
    - 使用 subprocess 参数列表调用 git，绝不拼接 shell 命令；
    - 校验仓库根目录、当前具名分支与远端地址，防止误操作父级或错误仓库；
    - 不自动 stash、rebase、解决冲突、强制推送、删除文件或修改 Git 全局配置；
    - finish 采用白名单限定提交范围，拦截范围外已暂存文件与疑似敏感内容，并在推送后实时核验远端 SHA。
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

EXPECTED_GITHUB_REPO = "PyCodeGuru/project-lab"
MAX_FILE_SIZE_BYTES = 1_048_576  # 单文件上限 1 MiB，防止误提交大型实验产物

ROOT_ALLOWED_FILES = {
    "README.md",
    "GUIDELINES.md",
    "AGENTS.md",
    "INDEX.md",
    ".gitignore",
}
TOP_ALLOWED_DIRS = {"docs", "inbox", "knowledge", "scripts"}
SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")

# 退出码定义
EXIT_OK = 0
EXIT_USAGE_ERROR = 2
EXIT_REPO_ERROR = 3
EXIT_SYNC_BLOCKED = 4
EXIT_SENSITIVE_FOUND = 5
EXIT_PUSH_FAILED = 6

# 敏感文件名黑名单规则（即使误放入允许目录也必须拦截）
FORBIDDEN_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore"}
SAFE_ENV_NAMES = {".env.example", ".env.sample", ".env.template"}
PLACEHOLDER_HINTS = (
    "example",
    "sample",
    "dummy",
    "placeholder",
    "your_",
    "your-",
    "changeme",
    "replace_me",
    "xxxx",
    "****",
)

# 启发式内容扫描模式（拆分特征字面量，避免脚本扫描自身源码时产生自匹配误报）
SENSITIVE_LINE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "私钥或加密证书块",
        re.compile(r"-----" + r"BEGIN [A-Z0-9 ]*PRIVATE KEY" + r"-----"),
    ),
    (
        "GitHub 访问令牌",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    ),
    (
        "云服务或第三方 API 密钥",
        re.compile(
            r"\b(?:AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9_-]{20,})\b"
        ),
    ),
    (
        "疑似硬编码密钥或密码赋值",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|password|passwd)"
            r"\s*[:=]\s*['\"]([A-Za-z0-9/+_=.-]{12,})['\"]"
        ),
    ),
    (
        "疑似 EDA / 内部许可证特征",
        re.compile(r"(?i)\b(?:DAEMON\s+cdslmd|FEATURE\s+\S+\s+cdslmd)\b"),
    ),
    (
        "本地个人目录绝对路径",
        re.compile(
            r"(?:^|[\s'\"(=:`])(?:/"
            + r"Users/[A-Za-z0-9._-]+/|/"
            + r"home/[A-Za-z0-9._-]+/|[A-Za-z]:\\\\"
            + r"Users\\\\[A-Za-z0-9._-]+\\\\)"
        ),
    ),
]


def get_lab_root() -> Path:
    """根据脚本自身物理位置确定 project-lab 根目录。"""
    return Path(__file__).resolve().parent.parent


def run_git(lab_root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    """以参数列表方式在仓库根目录安全执行 git 命令，禁用 shell 拼接与交互终端提示。"""
    return subprocess.run(
        ["git", *args],
        cwd=str(lab_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def split_nul_paths(raw: str) -> list[str]:
    """解析 git -z 输出的 NUL 分隔路径列表。"""
    if not raw:
        return []
    return [item for item in raw.split("\0") if item]


def validate_remote_url(url: str) -> tuple[bool, str]:
    """
    校验远端 origin 地址合法性：
    - 若指向 github.com，必须精确归属于 PyCodeGuru/project-lab，防止误推其他 GitHub 仓库；
    - 若为本地目录路径或 file://（用于隔离沙箱与临时 bare 远端测试），允许通过。
    """
    cleaned = url.strip()
    if not cleaned:
        return False, "远端 origin 地址为空。"

    gh_https = re.match(r"^https?://github\.com/([^/\s]+/[^/\s]+?)(?:\.git)?/?$", cleaned)
    gh_ssh = re.match(r"^(?:git@github\.com:|ssh://git@github\.com/)([^/\s]+/[^/\s]+?)(?:\.git)?/?$", cleaned)
    matched = gh_https or gh_ssh
    if matched:
        repo_slug = matched.group(1)
        if repo_slug != EXPECTED_GITHUB_REPO:
            return (
                False,
                f"远端 GitHub 仓库不匹配：当前为 '{repo_slug}'，预期为 '{EXPECTED_GITHUB_REPO}'。",
            )
        return True, ""

    if "github.com" in cleaned.lower():
        return False, f"无法解析或不受信任的 GitHub 远端地址格式：{cleaned}"

    # 非 GitHub 远程主机（例如其他托管域名）同样拒绝，仅放行本地文件系统 bare 仓库路径做隔离验证
    if re.match(r"^(?:https?|ssh|git)://", cleaned) or re.match(r"^[^/\\]+@[^:]+:", cleaned):
        return (
            False,
            f"远端地址指向非预期远程主机：{cleaned}（仅允许 GitHub '{EXPECTED_GITHUB_REPO}' 或本地验证路径）。",
        )

    return True, ""


def verify_repo_context(
    lab_root: Path,
    require_origin: bool,
) -> tuple[bool, str, str, str]:
    """
    校验目标仓库根目录、特征文件、当前具名分支与远端 origin。
    返回: (ok, error_msg, branch_name, origin_url)
    """
    # 1. 确认工作区关键特征文件存在
    for marker in ("README.md", "GUIDELINES.md", "INDEX.md"):
        if not (lab_root / marker).is_file():
            return False, f"目录结构异常：缺少关键文件 {lab_root / marker}", "", ""

    # 2. 确认 git 仓库顶层目录严格等于 project-lab 自身（防止误操作父级仓库）
    res_top = run_git(lab_root, ["rev-parse", "--show-toplevel"])
    if res_top.returncode != 0:
        return (
            False,
            f"当前目录尚不是 Git 仓库：{lab_root}\n提示：请先在 project-lab 根目录完成 git init。",
            "",
            "",
        )

    actual_top = Path(res_top.stdout.strip()).resolve()
    expected_top = lab_root.resolve()
    if actual_top != expected_top:
        return (
            False,
            f"安全拦截：检测到 Git 顶层目录为 {actual_top}，而非 {expected_top}（project-lab 位于父级仓库内部）。",
            "",
            "",
        )

    # 3. 检查当前具名分支（兼容尚无首次提交的 unborn HEAD，拒绝游离 HEAD）
    res_branch = run_git(lab_root, ["symbolic-ref", "--quiet", "--short", "HEAD"])
    if res_branch.returncode != 0 or not res_branch.stdout.strip():
        return (
            False,
            "当前处于游离 HEAD（detached HEAD）状态，已拒绝同步操作。请先切换回具名分支。",
            "",
            "",
        )
    branch = res_branch.stdout.strip()

    # 4. 检查远端 origin
    res_origin = run_git(lab_root, ["remote", "get-url", "origin"])
    origin_url = res_origin.stdout.strip() if res_origin.returncode == 0 else ""
    if not origin_url:
        if require_origin:
            return False, "尚未配置远端 'origin'，无法执行远端同步操作。", branch, ""
        return True, "", branch, ""

    ok_url, url_err = validate_remote_url(origin_url)
    if not ok_url:
        return False, f"远端安全校验失败：{url_err}", branch, origin_url

    return True, "", branch, origin_url


def has_local_head(lab_root: Path) -> bool:
    """判断本地当前分支是否已有至少一次提交。"""
    return run_git(lab_root, ["rev-parse", "--verify", "HEAD"]).returncode == 0


def remote_branch_exists(lab_root: Path, branch: str) -> bool:
    """判断本地缓存的远端跟踪分支 refs/remotes/origin/<branch> 是否存在。"""
    return (
        run_git(lab_root, ["rev-parse", "--verify", f"refs/remotes/origin/{branch}"]).returncode
        == 0
    )


def get_ahead_behind(lab_root: Path, branch: str) -> tuple[int, int, str]:
    """
    计算本地分支相对于 origin/<branch> 的 (ahead, behind) 计数及状态描述。
    """
    local_exists = has_local_head(lab_root)
    remote_exists = remote_branch_exists(lab_root, branch)

    if not local_exists and not remote_exists:
        return 0, 0, "本地与远端均尚无提交"
    if local_exists and not remote_exists:
        cnt_res = run_git(lab_root, ["rev-list", "--count", "HEAD"])
        ahead = int(cnt_res.stdout.strip()) if cnt_res.returncode == 0 else 1
        return ahead, 0, f"远端尚无 '{branch}' 分支（本地有 {ahead} 个待推送提交）"
    if not local_exists and remote_exists:
        cnt_res = run_git(lab_root, ["rev-list", "--count", f"refs/remotes/origin/{branch}"])
        behind = int(cnt_res.stdout.strip()) if cnt_res.returncode == 0 else 1
        return 0, behind, f"本地尚无提交，远端已有 {behind} 个提交"

    res = run_git(
        lab_root,
        ["rev-list", "--left-right", "--count", f"HEAD...refs/remotes/origin/{branch}"],
    )
    if res.returncode != 0:
        raise RuntimeError(f"无法比较本地与远端分支差异：{res.stderr.strip()}")
    parts = res.stdout.strip().split()
    ahead, behind = int(parts[0]), int(parts[1])

    if ahead == 0 and behind == 0:
        desc = "与远端一致"
    elif ahead > 0 and behind == 0:
        desc = f"本地领先远端 {ahead} 个提交（待推送）"
    elif ahead == 0 and behind > 0:
        desc = f"本地落后远端 {behind} 个提交（可拉取更新）"
    else:
        desc = f"分支已分叉（本地领先 {ahead} 个提交，同时落后远端 {behind} 个提交）"
    return ahead, behind, desc


def collect_working_tree_changes(lab_root: Path) -> tuple[list[str], list[str], list[str]]:
    """
    收集工作区三类变更路径（相对仓库根目录的 POSIX 路径）：
    返回: (staged_files, unstaged_tracked_files, untracked_files)
    """
    r_staged = run_git(lab_root, ["diff", "--cached", "--name-only", "-z"])
    r_unstaged = run_git(lab_root, ["diff", "--name-only", "-z"])
    r_untracked = run_git(lab_root, ["ls-files", "--others", "--exclude-standard", "-z"])

    staged = sorted(set(split_nul_paths(r_staged.stdout)))
    unstaged = sorted(set(split_nul_paths(r_unstaged.stdout)))
    untracked = sorted(set(split_nul_paths(r_untracked.stdout)))
    return staged, unstaged, untracked


def is_allowed_sync_path(rel_path: str) -> bool:
    """
    按 project-lab 规范白名单判定文件是否允许纳入同步提交范围：
    - 根学习文档（README.md, GUIDELINES.md, AGENTS.md, INDEX.md, .gitignore）
    - docs/, inbox/, knowledge/, scripts/
    - templates/（但 templates/project/upstream/ 仅允许 .gitkeep）
    - projects/.gitkeep，以及 projects/<slug>/ 下的研究文档与原创 lab 内容
      （排除 upstream 第三方源码与 lab/output_large、lab/data_raw 大型目录）
    """
    norm = rel_path.strip("/")
    if not norm:
        return False

    parts = norm.split("/")
    # 拒绝任何路径段中的嵌套 .git 目录
    if ".git" in parts:
        return False

    if len(parts) == 1:
        return parts[0] in ROOT_ALLOWED_FILES

    top = parts[0]
    if top in TOP_ALLOWED_DIRS:
        return True

    if top == "templates":
        if norm.startswith("templates/project/upstream/"):
            return norm == "templates/project/upstream/.gitkeep"
        return True

    if top == "projects":
        if norm == "projects/.gitkeep":
            return True
        if len(parts) < 3:
            return False
        slug = parts[1]
        if not SLUG_RE.fullmatch(slug):
            return False
        # projects/<slug>/*.md 研究文档
        if len(parts) == 3:
            return parts[2].endswith(".md")
        sub = parts[2]
        if sub == "docs":
            return True
        if sub == "upstream":
            return norm == f"projects/{slug}/upstream/.gitkeep"
        if sub == "lab":
            if parts[3] in {"output_large", "data_raw"}:
                return False
            return True
        return False

    return False


def has_nested_git_dir(lab_root: Path, rel_path: str) -> bool:
    """检查目标路径或其位于仓库根以内的父级子目录是否包含嵌套 .git（防止引入 gitlink 子模块）。"""
    target = lab_root / rel_path
    if target.is_dir() and (target / ".git").exists():
        return True

    curr = target.parent
    lab_resolved = lab_root.resolve()
    while True:
        try:
            curr_resolved = curr.resolve()
        except OSError:
            break
        if curr_resolved == lab_resolved or lab_resolved not in curr_resolved.parents:
            break
        if (curr / ".git").exists():
            return True
        curr = curr.parent
    return False


def scan_staged_for_sensitive_content(lab_root: Path) -> list[str]:
    """
    对所有拟提交（已暂存且未删除）的文件执行基础敏感内容、体积与二进制辅助检查。
    注意：发现问题时只记录文件位置、行号与问题类别，绝不输出匹配到的秘密原值！
    """
    findings: list[str] = []

    # 检查暂存区是否存在 submodule / gitlink (mode 160000)
    r_index = run_git(lab_root, ["ls-files", "--stage", "-z"])
    for entry in split_nul_paths(r_index.stdout):
        # 格式: "<mode> <hash> <stage>\t<path>"
        meta, _, path_part = entry.partition("\t")
        if meta.startswith("160000 "):
            findings.append(f"{path_part} [嵌套 Git 仓库 / gitlink 子模块]")

    r_added_mod = run_git(
        lab_root,
        ["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"],
    )
    staged_paths = sorted(set(split_nul_paths(r_added_mod.stdout)))

    for rel_path in staged_paths:
        file_path = lab_root / rel_path
        name = file_path.name
        lower_name = name.lower()

        # 1. 文件名规则检查
        if (lower_name == ".env" or lower_name.startswith(".env.")) and lower_name not in SAFE_ENV_NAMES:
            findings.append(f"{rel_path} [禁止提交真实本地环境变量文件]")
            continue

        if file_path.suffix.lower() in FORBIDDEN_SUFFIXES or lower_name in {
            "id_rsa",
            "id_ed25519",
            ".netrc",
            ".pypirc",
        } or lower_name.startswith(("id_rsa.", "id_ed25519.")):
            findings.append(f"{rel_path} [疑似私钥、证书或本地凭据文件]")
            continue

        if ("secret" in lower_name or "credentials" in lower_name) and lower_name.endswith(".json"):
            findings.append(f"{rel_path} [疑似密钥或凭据 JSON 文件]")
            continue

        if not file_path.is_file():
            continue

        # 2. 文件大小上限检查
        size = file_path.stat().st_size
        if size > MAX_FILE_SIZE_BYTES:
            findings.append(
                f"{rel_path} [文件体积过大 ({size} bytes > {MAX_FILE_SIZE_BYTES} bytes)，疑似大型产物]"
            )
            continue

        # 3. 读取字节检查二进制与文本模式
        raw_bytes = file_path.read_bytes()
        if b"\x00" in raw_bytes:
            findings.append(f"{rel_path} [包含二进制 NUL 字节，疑似编译产物或非文本文档]")
            continue

        text = raw_bytes.decode("utf-8", errors="replace")
        for line_no, line in enumerate(text.splitlines(), start=1):
            for category, pattern in SENSITIVE_LINE_PATTERNS:
                match = pattern.search(line)
                if not match:
                    continue
                # 对通用 key=value 模式过滤明显的脱敏占位符示例
                if category == "疑似硬编码密钥或密码赋值" and match.lastindex:
                    val_lower = match.group(1).lower()
                    if any(hint in val_lower for hint in PLACEHOLDER_HINTS):
                        continue
                findings.append(f"{rel_path}:{line_no} [{category}]")

    return findings


def cmd_status(lab_root: Path, do_fetch: bool) -> int:
    """显示本地修改、当前分支及远端状态。"""
    ok, err, branch, origin_url = verify_repo_context(lab_root, require_origin=False)
    if not ok:
        print(f"[错误] {err}", file=sys.stderr)
        return EXIT_REPO_ERROR

    print(f"仓库根目录 : {lab_root}")
    print(f"当前分支   : {branch}")
    print(f"远端 origin: {origin_url if origin_url else '未配置'}")

    if origin_url:
        if do_fetch:
            res_fetch = run_git(lab_root, ["fetch", "--prune", "origin"])
            if res_fetch.returncode != 0:
                print(
                    f"[警告] 刷新远端失败：{res_fetch.stderr.strip()}\n"
                    "[提示] 以下远端对比基于本地缓存引用，可能过时。",
                    file=sys.stderr,
                )
            else:
                print("远端刷新   : 已从远端刷新最新引用（--fetch）")
        else:
            print("远端刷新   : 未联网刷新（[注意] 远端领先/落后状态基于本地缓存，可能过时；运行 start 或加 --fetch 可刷新）")

        ahead, behind, desc = get_ahead_behind(lab_root, branch)
        print(f"同步状态   : {desc} (ahead={ahead}, behind={behind})")

    staged, unstaged, untracked = collect_working_tree_changes(lab_root)
    if not staged and not unstaged and not untracked:
        print("工作区状态 : 干净（无未提交修改）")
    else:
        print("工作区状态 : 存在本地变更")
        if staged:
            print(f"  - 已暂存 ({len(staged)})：{', '.join(staged)}")
        if unstaged:
            print(f"  - 已修改未暂存 ({len(unstaged)})：{', '.join(unstaged)}")
        if untracked:
            print(f"  - 未跟踪文件 ({len(untracked)})：{', '.join(untracked)}")

    return EXIT_OK


def cmd_start(lab_root: Path) -> int:
    """刷新远端更新；仅在工作区干净且能够快进（Fast-Forward）时更新当前分支。"""
    ok, err, branch, origin_url = verify_repo_context(lab_root, require_origin=True)
    if not ok:
        print(f"[错误] {err}", file=sys.stderr)
        return EXIT_REPO_ERROR

    print(f"[1/3] 正在从远端刷新状态 ({origin_url}) ...")
    res_fetch = run_git(lab_root, ["fetch", "--prune", "origin"])
    if res_fetch.returncode != 0:
        print(
            f"[网络/远端错误] 无法获取远端更新：{res_fetch.stderr.strip()}\n"
            "已保留本地全部状态不变。",
            file=sys.stderr,
        )
        return EXIT_SYNC_BLOCKED

    staged, unstaged, untracked = collect_working_tree_changes(lab_root)
    is_clean = not (staged or unstaged or untracked)

    if not remote_branch_exists(lab_root, branch):
        print(f"[2/3] 远端尚不存在分支 'origin/{branch}'，无需拉取。")
        if not is_clean:
            print("[提示] 本地工作区存在未提交修改，已原样保留。")
        return EXIT_OK

    ahead, behind, desc = get_ahead_behind(lab_root, branch)
    print(f"[2/3] 分支对比：{desc}")

    # 分支已分叉：立即停止，不自动 rebase / merge
    if ahead > 0 and behind > 0:
        print(
            f"[停止] 检测到分支分叉（本地领先 {ahead}，远端领先 {behind}）。\n"
            "脚本不会自动 rebase 或覆盖历史。请使用 'git log --oneline --graph HEAD origin/"
            f"{branch}' 核查两侧提交后再人工整合。",
            file=sys.stderr,
        )
        return EXIT_SYNC_BLOCKED

    # 远端无新提交
    if behind == 0:
        if is_clean:
            print("[3/3] 当前本地分支已包含远端全部提交，无需更新。")
        else:
            print("[3/3] 远端无新提交；本地存在未提交修改，已原样保留工作区。")
        return EXIT_OK

    # 远端有新提交（behind > 0），但本地工作区不干净：停止并保留修改
    if not is_clean:
        print(
            f"[停止] 远端包含 {behind} 个本地尚未整合的新提交，但当前本地工作区存在未提交修改。\n"
            "为防止覆盖本地工作，脚本未执行合并或 stash，所有本地文件已原样保留。\n"
            f"建议：先运行 'git diff --name-status HEAD..origin/{branch}' 与 'git status' 检查改动是否重叠。",
            file=sys.stderr,
        )
        return EXIT_SYNC_BLOCKED

    # 工作区干净且 ahead == 0, behind > 0：执行纯快进更新
    print(f"[3/3] 工作区干净，正在快进更新 '{branch}' 至 'origin/{branch}' ...")
    if has_local_head(lab_root):
        res_ff = run_git(lab_root, ["merge", "--ff-only", f"refs/remotes/origin/{branch}"])
    else:
        res_ff = run_git(lab_root, ["reset", "--hard", f"refs/remotes/origin/{branch}"])

    if res_ff.returncode != 0:
        print(f"[错误] 快进更新失败：{res_ff.stderr.strip()}", file=sys.stderr)
        return EXIT_SYNC_BLOCKED

    head_sha = run_git(lab_root, ["rev-parse", "HEAD"]).stdout.strip()
    print(f"[完成] 已安全快进更新至最新提交：{head_sha}")
    return EXIT_OK


def verify_remote_head_sha(lab_root: Path, branch: str, expected_sha: str) -> tuple[bool, str]:
    """通过 git ls-remote 直接向远端查询分支 SHA，核实与本地 HEAD 是否一致。"""
    res_ls = run_git(lab_root, ["ls-remote", "--heads", "origin", f"refs/heads/{branch}"])
    if res_ls.returncode != 0:
        return False, f"查询远端分支 SHA 失败：{res_ls.stderr.strip()}"

    line = res_ls.stdout.strip().splitlines()
    if not line:
        return False, f"远端未找到分支 refs/heads/{branch}"

    remote_sha = line[0].split()[0].strip()
    if remote_sha != expected_sha:
        return (
            False,
            f"远端 SHA ({remote_sha}) 与本地 HEAD ({expected_sha}) 不一致！",
        )
    return True, remote_sha


def cmd_finish(lab_root: Path, message: str) -> int:
    """获取远端状态、限定范围暂存、展示差异并做敏感扫描、提交、推送及核验远端 SHA。"""
    clean_msg = message.strip()
    if not clean_msg:
        print("[参数错误] --message 提交说明不能为空。", file=sys.stderr)
        return EXIT_USAGE_ERROR

    ok, err, branch, origin_url = verify_repo_context(lab_root, require_origin=True)
    if not ok:
        print(f"[错误] {err}", file=sys.stderr)
        return EXIT_REPO_ERROR

    # 检查仓库已配置的作者身份（不猜测、不修改全局配置）
    user_name = run_git(lab_root, ["config", "--get", "user.name"]).stdout.strip()
    user_email = run_git(lab_root, ["config", "--get", "user.email"]).stdout.strip()
    if not user_name or not user_email:
        print(
            "[停止] 当前仓库尚未配置 Git 作者身份（user.name / user.email）。\n"
            "请在当前仓库内显式设置（如 git config --local user.name ... 与 user.email ...）后再试。",
            file=sys.stderr,
        )
        return EXIT_REPO_ERROR

    # 1. 刷新远端状态，检查远端是否领先或分叉
    print(f"[1/6] 正在获取远端状态 ({origin_url}) ...")
    res_fetch = run_git(lab_root, ["fetch", "--prune", "origin"])
    if res_fetch.returncode != 0:
        print(
            f"[停止] 无法连接远端获取最新状态：{res_fetch.stderr.strip()}\n"
            "为避免在未知远端状态下产生冲突，已保留本地所有修改并停止同步。",
            file=sys.stderr,
        )
        return EXIT_SYNC_BLOCKED

    ahead, behind, desc = get_ahead_behind(lab_root, branch)
    if behind > 0:
        print(
            f"[停止] 远端包含本地尚未整合的提交（{desc}）。\n"
            "已原样保留本地所有修改。请先核查远端变化（如 git diff HEAD..origin/"
            f"{branch}），整合后再执行 finish。",
            file=sys.stderr,
        )
        return EXIT_SYNC_BLOCKED

    # 2. 检查已暂存区是否存在范围外文件（防止夹带提交）
    staged, unstaged, untracked = collect_working_tree_changes(lab_root)
    invalid_staged = [
        p for p in staged if (not is_allowed_sync_path(p) or has_nested_git_dir(lab_root, p))
    ]
    if invalid_staged:
        print(
            "[停止] 检测到已暂存区包含超出同步白名单范围或含嵌套 Git 仓库的内容，拒绝夹带提交：",
            file=sys.stderr,
        )
        for p in invalid_staged:
            print(f"  - {p}", file=sys.stderr)
        print("请人工核查并移出暂存区（如 git restore --staged <file>）后再试。", file=sys.stderr)
        return EXIT_SYNC_BLOCKED

    # 3. 筛选允许范围内的变更进行暂存；范围外意外文件仅提示跳过，绝不自动加入
    candidates = sorted(set(unstaged) | set(untracked))
    eligible_to_stage: list[str] = []
    skipped_out_of_scope: list[str] = []
    nested_git_blocked: list[str] = []

    for p in candidates:
        if not is_allowed_sync_path(p):
            skipped_out_of_scope.append(p)
        elif has_nested_git_dir(lab_root, p):
            nested_git_blocked.append(p)
        else:
            eligible_to_stage.append(p)

    if nested_git_blocked:
        print("[停止] 在同步范围内检测到嵌套 Git 仓库（.git），已中止同步：", file=sys.stderr)
        for p in nested_git_blocked:
            print(f"  - {p}", file=sys.stderr)
        return EXIT_SYNC_BLOCKED

    if skipped_out_of_scope:
        print("[提示] 以下文件不在同步白名单范围内，已跳过（未纳入本次提交）：")
        for p in skipped_out_of_scope:
            print(f"  - {p}")

    if eligible_to_stage:
        res_add = run_git(lab_root, ["add", "--", *eligible_to_stage])
        if res_add.returncode != 0:
            print(f"[错误] 暂存白名单文件失败：{res_add.stderr.strip()}", file=sys.stderr)
            return EXIT_REPO_ERROR

    # 重新读取最终暂存列表
    final_staged = sorted(
        set(split_nul_paths(run_git(lab_root, ["diff", "--cached", "--name-only", "-z"]).stdout))
    )

    # 4. 判断是否有新修改需要提交，或仅需补推已有的本地未推送提交
    if final_staged:
        print(f"[2/6] 拟提交文件列表（共 {len(final_staged)} 个）：")
        name_status = run_git(lab_root, ["diff", "--cached", "--name-status"]).stdout.strip()
        diff_stat = run_git(lab_root, ["diff", "--cached", "--stat"]).stdout.strip()
        if name_status:
            print(name_status)
        if diff_stat:
            print("\n差异统计：")
            print(diff_stat)

        print(
            "\n[3/6] 正在执行基础敏感内容与体积辅助检查 ...\n"
            "      （声明：启发式扫描仅作辅助防呆，不能替代人工审阅，无法保证绝对无敏感信息）"
        )
        findings = scan_staged_for_sensitive_content(lab_root)
        if findings:
            print(
                "\n[暂停同步] 发现疑似敏感、违规路径或超大内容（仅报告位置与类别，不打印原值）：",
                file=sys.stderr,
            )
            for item in findings:
                print(f"  - {item}", file=sys.stderr)
            print("本地文件与暂存区已保留现场，请人工核实处理后再执行同步。", file=sys.stderr)
            return EXIT_SENSITIVE_FOUND

        print("[4/6] 检查通过，正在创建本地提交 ...")
        res_commit = run_git(lab_root, ["commit", "-m", clean_msg])
        if res_commit.returncode != 0:
            print(f"[错误] 创建本地提交失败：{res_commit.stderr.strip()}", file=sys.stderr)
            return EXIT_REPO_ERROR
    else:
        # 无新修改：检查是否存在尚未推送的本地提交
        ahead, behind, desc = get_ahead_behind(lab_root, branch)
        if ahead == 0:
            print("[完成] 工作区无白名单内待提交修改，且本地与远端已完全一致，无需同步。")
            return EXIT_OK
        print(
            f"[2/6] 工作区无新修改；检测到本地有 {ahead} 个未推送提交，远端无冲突，准备继续推送 ..."
        )

    local_head = run_git(lab_root, ["rev-parse", "HEAD"]).stdout.strip()
    print(f"[5/6] 正在推送本地提交 ({local_head[:12]}) 至 origin/{branch} ...")
    res_push = run_git(lab_root, ["push", "-u", "origin", branch])
    if res_push.returncode != 0:
        print(
            f"\n[推送失败] 远端同步未完成：{res_push.stderr.strip()}\n"
            f"[状态保留] 本地提交已安全保留（HEAD: {local_head}），绝不会丢失。\n"
            f"[重试方法] 待网络或远端权限恢复后，重新运行：\n"
            f'           python3 scripts/sync.py finish --message "{clean_msg}"',
            file=sys.stderr,
        )
        return EXIT_PUSH_FAILED

    print("[6/6] 正在核对远端分支 SHA 与本地 HEAD ...")
    verified, verify_detail = verify_remote_head_sha(lab_root, branch, local_head)
    if not verified:
        print(
            f"[核验失败] 推送命令已返回，但远端一致性校验未通过：{verify_detail}",
            file=sys.stderr,
        )
        return EXIT_PUSH_FAILED

    print(f"[同步成功] 本地 HEAD 与远端 origin/{branch} SHA 完全一致：{verify_detail}")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 scripts/sync.py",
        description="project-lab 安全多端同步辅助工具（仅限 Python 标准库）",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_status = subparsers.add_parser("status", help="显示本地修改、当前分支与远端同步状态")
    p_status.add_argument(
        "--fetch",
        action="store_true",
        help="先从远端刷新最新引用后再显示对比状态",
    )

    subparsers.add_parser(
        "start",
        help="刷新远端更新；仅在工作区干净且可快进时更新当前分支",
    )

    p_finish = subparsers.add_parser(
        "finish",
        help="获取远端状态、限定白名单暂存、扫描敏感信息、提交并推送核验",
    )
    p_finish.add_argument(
        "-m",
        "--message",
        required=True,
        help="本次 Git 提交说明（必填）",
    )
    return parser


def main(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv[1:])
    lab_root = get_lab_root()

    if args.command == "status":
        return cmd_status(lab_root, do_fetch=args.fetch)
    if args.command == "start":
        return cmd_start(lab_root)
    if args.command == "finish":
        return cmd_finish(lab_root, message=args.message)

    parser.print_help()
    return EXIT_USAGE_ERROR


if __name__ == "__main__":
    sys.exit(main(sys.argv))
