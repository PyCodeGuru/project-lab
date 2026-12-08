#!/usr/bin/env python3
"""
project-lab 新项目初始化脚本（仅使用 Python 标准库）

用法:
    python3 scripts/new_project.py <project-slug>

职责:
    1. 校验 <project-slug> 合法性，拒绝非法字符与路径穿越；
    2. 基于脚本自身位置定位 project-lab 根目录，不依赖调用者当前工作目录；
    3. 将 templates/project 复制到 projects/<project-slug>（已存在时报错退出，绝不覆盖）；
    4. 替换模板中的项目名占位符 {{PROJECT_SLUG}}；
    5. 向 INDEX.md 追加“待筛选”条目（不虚构来源与核心问题）；
    6. 若中途发生异常，明确汇报已完成步骤与失败位置，避免静默留下不一致状态。
"""

from __future__ import annotations

import datetime
import re
import shutil
import sys
from pathlib import Path

# 仅允许小写英文字母、数字和中划线，且首尾必须为小写字母或数字
SLUG_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")
PLACEHOLDER = "{{PROJECT_SLUG}}"

EXIT_USAGE_ERROR = 2
EXIT_INVALID_SLUG = 3
EXIT_WORKSPACE_ERROR = 4
EXIT_ALREADY_EXISTS = 5
EXIT_EXECUTION_ERROR = 6


def validate_slug(raw_slug: str) -> tuple[bool, str]:
    """校验项目标识 slug，拒绝路径穿越、空字符串与非法字符。"""
    if not raw_slug:
        return False, "项目名称（project-slug）不能为空。"

    if "/" in raw_slug or "\\" in raw_slug or ".." in raw_slug:
        return (
            False,
            f"非法项目名称 '{raw_slug}'：检测到路径分隔符或 '..'，拒绝路径穿越。",
        )

    if not SLUG_PATTERN.fullmatch(raw_slug):
        return (
            False,
            f"非法项目名称 '{raw_slug}'：仅允许小写英文字母（a-z）、数字（0-9）和中划线（-），"
            "且不能以中划线开头或结尾。",
        )

    return True, ""


def index_contains_slug(index_text: str, slug: str) -> bool:
    """检查 INDEX.md 表格中是否已存在同名项目条目。"""
    escaped = re.escape(slug)
    row_pattern = re.compile(
        rf"^\|\s*(?:`{escaped}`|\[{escaped}\]\([^)]+\)|{escaped})\s*\|",
        re.MULTILINE,
    )
    return bool(row_pattern.search(index_text))


def replace_placeholders(project_dir: Path, slug: str) -> list[Path]:
    """替换新项目目录下所有 Markdown 文件中的项目名占位符，并校验无残留。"""
    updated_files: list[Path] = []
    for md_file in sorted(project_dir.rglob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        if PLACEHOLDER in content:
            new_content = content.replace(PLACEHOLDER, slug)
            md_file.write_text(new_content, encoding="utf-8")
            updated_files.append(md_file)

        # 二次校验，防止遗漏未替换的占位符
        final_content = md_file.read_text(encoding="utf-8")
        if PLACEHOLDER in final_content:
            raise RuntimeError(f"文件 {md_file} 仍残留未替换的占位符 {PLACEHOLDER}")

    return updated_files


def append_index_entry(index_path: Path, slug: str) -> None:
    """向 INDEX.md 追加一条初始状态为‘待筛选’的项目记录，不虚构来源和研究问题。"""
    today = datetime.date.today().isoformat()
    entry_line = (
        f"| [{slug}](projects/{slug}/README.md) "
        f"| 待填写 "
        f"| 待填写 "
        f"| 待筛选 "
        f"| {today} "
        f"| 补充来源与唯一核心问题后筛选 |\n"
    )

    existing = index_path.read_text(encoding="utf-8")
    separator = "" if (not existing or existing.endswith("\n")) else "\n"
    index_path.write_text(existing + separator + entry_line, encoding="utf-8")


def print_failure_report(
    error_msg: str,
    completed_steps: list[str],
    pending_steps: list[str],
) -> None:
    """当执行过程中断时，清晰报告错误原因、已完成部分与未完成部分。"""
    print(f"[错误] {error_msg}", file=sys.stderr)
    if completed_steps:
        print("\n[状态报告] 失败前已完成的部分：", file=sys.stderr)
        for item in completed_steps:
            print(f"  - [已完成] {item}", file=sys.stderr)
        if pending_steps:
            print("[状态报告] 尚未完成的部分（请核查一致性）：", file=sys.stderr)
            for item in pending_steps:
                print(f"  - [未完成] {item}", file=sys.stderr)
    else:
        print("[状态报告] 未对工作区产生任何文件写入或修改。", file=sys.stderr)


def main(argv: list[str]) -> int:
    # 1. 参数解析与帮助提示
    if len(argv) == 2 and argv[1] in ("-h", "--help"):
        print("用法: python3 scripts/new_project.py <project-slug>")
        print("说明: <project-slug> 仅允许小写英文字母、数字和中划线（如 tiny-compiler）。")
        return 0

    if len(argv) != 2:
        print(
            "参数错误：必须提供且仅提供一个 <project-slug>。\n"
            "用法：python3 scripts/new_project.py <project-slug>",
            file=sys.stderr,
        )
        return EXIT_USAGE_ERROR

    slug = argv[1]
    is_valid, reason = validate_slug(slug)
    if not is_valid:
        print(f"[非法输入] {reason}", file=sys.stderr)
        return EXIT_INVALID_SLUG

    # 2. 基于脚本自身路径定位工作区根目录，不依赖调用者当前目录（CWD）
    script_path = Path(__file__).resolve()
    lab_root = script_path.parent.parent
    template_dir = lab_root / "templates" / "project"
    projects_dir = lab_root / "projects"
    index_path = lab_root / "INDEX.md"

    # 3. 写入前检查工作区结构完整性（零副作用预检）
    if not template_dir.is_dir():
        print(f"[工作区异常] 找不到项目模板目录：{template_dir}", file=sys.stderr)
        return EXIT_WORKSPACE_ERROR

    if not projects_dir.is_dir():
        print(f"[工作区异常] 找不到 projects 目录：{projects_dir}", file=sys.stderr)
        return EXIT_WORKSPACE_ERROR

    if not index_path.is_file():
        print(f"[工作区异常] 找不到索引文件：{index_path}", file=sys.stderr)
        return EXIT_WORKSPACE_ERROR

    # 4. 纵深防御：校验解析后的目标路径严格位于 projects/ 直接子目录
    projects_root_resolved = projects_dir.resolve()
    target_dir = projects_dir / slug
    target_resolved = target_dir.resolve()
    if target_resolved.parent != projects_root_resolved:
        print(
            f"[安全拦截] 目标路径越界：{target_resolved} 不在 {projects_root_resolved} 下。",
            file=sys.stderr,
        )
        return EXIT_INVALID_SLUG

    # 5. 防覆盖检查：目标目录或同名索引已存在时拒绝执行
    if target_dir.exists() or target_dir.is_symlink():
        print(
            f"[已存在] 目标项目目录已存在，拒绝覆盖：{target_dir}",
            file=sys.stderr,
        )
        return EXIT_ALREADY_EXISTS

    try:
        index_text = index_path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"[读取失败] 无法读取索引文件 {index_path}：{exc}", file=sys.stderr)
        return EXIT_EXECUTION_ERROR

    if index_contains_slug(index_text, slug):
        print(
            f"[冲突] INDEX.md 中已存在项目 '{slug}' 的记录，拒绝重复添加：{index_path}",
            file=sys.stderr,
        )
        return EXIT_ALREADY_EXISTS

    # 6. 分阶段执行创建、占位符替换与索引更新，并跟踪已完成步骤
    completed_steps: list[str] = []
    pending_steps: list[str] = [
        f"复制模板目录至 {target_dir}",
        f"替换 {target_dir} 下的项目名占位符 {PLACEHOLDER}",
        f"向 {index_path} 追加 '{slug}' 的‘待筛选’条目",
    ]

    try:
        # 阶段 A：复制模板（dirs_exist_ok=False 确保原子防覆盖）
        shutil.copytree(template_dir, target_dir, symlinks=False, dirs_exist_ok=False)
        completed_steps.append(pending_steps.pop(0))

        # 阶段 B：替换模板占位符
        updated_files = replace_placeholders(target_dir, slug)
        completed_steps.append(
            f"已替换 {len(updated_files)} 个模板文件中的占位符（位于 {target_dir}）"
        )
        pending_steps.pop(0)

        # 阶段 C：追加 INDEX.md 索引条目
        append_index_entry(index_path, slug)
        completed_steps.append(pending_steps.pop(0))

    except Exception as exc:  # noqa: BLE001
        print_failure_report(str(exc), completed_steps, pending_steps)
        return EXIT_EXECUTION_ERROR

    print(f"[成功] 已初始化项目研究目录：{target_dir}")
    print(f"[索引] 已在 {index_path} 添加 '{slug}'（状态：待筛选）")
    print(f"[下一步] 请编辑 {target_dir / 'README.md'} 填写来源链接与唯一核心问题。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
