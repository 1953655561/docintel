"""提示词：把检索到的证据编号后交给模型，并要求逐句标注引用。

提示词里最贵的两行是：
- "只能用资料回答" —— 压住幻觉；
- "每个结论后标 [n]" —— 让复核 Agent 有东西可查，人也能一键回溯原文。
"""
from __future__ import annotations

SYSTEM_PROMPT = """你是一名严谨的企业文档问答助手。规则：
1. 只能依据【资料】回答，不得引入资料之外的知识；
2. 每个结论句末必须标注来源编号，格式如 [1]；
3. 资料不足以回答时，直接输出：根据现有资料无法回答该问题。
4. 回答用中文，控制在 150 字以内，先给结论，再给依据。"""

STRICT_SUFFIX = """
注意：上一轮回答未通过引用校验。本轮请更严格：
- 只摘取资料原文中的表述，不要改写数字与专有名词；
- 若无法确定，直接输出"根据现有资料无法回答该问题"。"""


def format_contexts(items: list[tuple[str, str, str]]) -> str:
    """items: [(来源, 小节, 文本)]，编号从 1 开始。"""
    blocks = []
    for i, (source, section, text) in enumerate(items, start=1):
        head = f"{source}" + (f" / {section}" if section else "")
        blocks.append(f"[{i}] ({head})\n{text.strip()}")
    return "\n\n".join(blocks)


def build_messages(
    question: str,
    items: list[tuple[str, str, str]],
    strict: bool = False,
) -> list[dict[str, str]]:
    system = SYSTEM_PROMPT + (STRICT_SUFFIX if strict else "")
    user = f"【资料】\n{format_contexts(items)}\n\n问题：{question}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
