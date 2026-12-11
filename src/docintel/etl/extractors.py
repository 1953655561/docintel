"""抽取器：把不同格式的文件统一成 (来源, 文本)。

支持 .md / .txt / .csv / .json 为必选（纯标准库）；
.pdf / .xlsx 为可选，缺依赖时返回 skip 原因而不是抛异常 ——
数据管道里"这条文件跳过"比"整批失败"更符合生产习惯。
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from ..models import RawDoc

TEXT_EXT = {".md", ".txt"}
TABLE_EXT = {".csv"}
JSON_EXT = {".json"}
OPTIONAL_EXT = {".pdf", ".xlsx", ".xls"}


def _read_text(path: Path) -> str:
    # utf-8-sig 优先：CSV 常带 BOM，用 utf-8 读会把 \ufeff 留在首个字段名里
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def _flatten(value: Any, prefix: str = "") -> list[str]:
    """把嵌套 JSON 压成 `key: value` 行，便于检索与人工核对。"""
    lines: list[str] = []
    if isinstance(value, dict):
        for key, sub in value.items():
            lines.extend(_flatten(sub, f"{prefix}{key}." if prefix else f"{key}."))
    elif isinstance(value, list):
        for idx, sub in enumerate(value):
            lines.extend(_flatten(sub, f"{prefix}{idx}."))
    else:
        key = prefix.rstrip(".") or "value"
        lines.append(f"{key}: {value}")
    return lines


def _extract_csv(path: Path) -> str:
    raw = _read_text(path)
    reader = csv.DictReader(io.StringIO(raw))
    lines: list[str] = []
    for i, row in enumerate(reader, start=1):
        cells = "；".join(f"{k}: {v}" for k, v in row.items() if k and v not in (None, ""))
        if cells:
            lines.append(f"第{i}行 {cells}")
    return "\n".join(lines)


def _extract_json(path: Path) -> str:
    data = json.loads(_read_text(path))
    return "\n".join(_flatten(data))


def _extract_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:  # pragma: no cover - 依赖可选
        raise RuntimeError("需要安装 pypdf 才能解析 PDF") from exc
    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _extract_xlsx(path: Path) -> str:
    try:
        from openpyxl import load_workbook  # type: ignore
    except ImportError as exc:  # pragma: no cover - 依赖可选
        raise RuntimeError("需要安装 openpyxl 才能解析 Excel") from exc
    wb = load_workbook(str(path), read_only=True, data_only=True)
    lines: list[str] = []
    for sheet in wb.worksheets:
        lines.append(f"工作表 {sheet.title}")
        for i, row in enumerate(sheet.iter_rows(values_only=True), start=1):
            cells = "；".join(str(v) for v in row if v not in (None, ""))
            if cells:
                lines.append(f"第{i}行 {cells}")
    return "\n".join(lines)


def extract(path: Path, root: Path) -> tuple[RawDoc | None, str | None]:
    """返回 (文档, 跳过原因)，两者必有其一。"""
    ext = path.suffix.lower()
    try:
        if ext in TEXT_EXT:
            text = _read_text(path)
        elif ext in TABLE_EXT:
            text = _extract_csv(path)
        elif ext in JSON_EXT:
            text = _extract_json(path)
        elif ext == ".pdf":
            text = _extract_pdf(path)
        elif ext in {".xlsx", ".xls"}:
            text = _extract_xlsx(path)
        else:
            return None, f"不支持的格式 {ext}"
    except Exception as exc:  # noqa: BLE001 - 单文件失败不应中断整批
        return None, f"抽取失败：{exc}"

    if not text.strip():
        return None, "抽取结果为空"

    source = path.relative_to(root).as_posix()
    return RawDoc(source=source, text=text, ext=ext), None


def discover(root: Path) -> list[Path]:
    exts = TEXT_EXT | TABLE_EXT | JSON_EXT | OPTIONAL_EXT
    return sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in exts)
