from __future__ import annotations

import hashlib
import re
import struct
from typing import Any

TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]+")
STOPWORDS = {
    "一个",
    "这个",
    "可以",
    "应该",
    "以及",
    "因为",
    "所以",
    "我们",
    "用户",
    "系统",
    "知识",
    "信息",
    "进行",
    "通过",
    "the",
    "and",
    "with",
}
CONFLICT_MARKERS = ("矛盾", "冲突", "风险", "限制", "相反", "问题", "失败", "不能", "不应")
CONCEPT_ALIASES = {
    "知识组织": ("知识管理", "知识库", "知识图谱", "灵感", "分类", "检索"),
    "关系发现": ("关系", "关联", "连接", "发现"),
    "矛盾与冲突": ("矛盾", "冲突", "张力", "风险", "反例"),
    "融合与创新": ("融合", "组合", "创新", "方案"),
    "验证行动": ("验证", "行动", "实验", "下一步"),
    "隐私与同步": ("隐私", "加密", "同步", "云端", "安全"),
}


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for part in TOKEN_PATTERN.findall(text.casefold()):
        if re.fullmatch(r"[\u4e00-\u9fff]+", part):
            tokens.extend(
                part[index : index + 2]
                for index in range(max(len(part) - 1, 1))
                if part[index : index + 2] not in STOPWORDS
            )
        elif len(part) > 1 and part not in STOPWORDS:
            tokens.append(part)
    return tokens


def first_line(text: str, fallback: str = "未命名灵感") -> str:
    line = next((item.strip() for item in text.splitlines() if item.strip()), fallback)
    return line[:80]


def summarize(text: str, limit: int = 180) -> str:
    normalized = re.sub(r"\s+", " ", text).strip()
    if len(normalized) <= limit:
        return normalized
    return f"{normalized[:limit].rstrip()}…"


def tags(text: str, limit: int = 8) -> list[str]:
    counts: dict[str, int] = {}
    for token in tokenize(text):
        counts[token] = counts.get(token, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [token for token, _count in ranked[:limit]]


def concepts(text: str) -> set[str]:
    return {
        concept
        for concept, aliases in CONCEPT_ALIASES.items()
        if any(alias in text for alias in aliases)
    }


def image_metadata(content: bytes, mime_type: str) -> dict[str, Any]:
    width = 0
    height = 0
    if content.startswith(b"\x89PNG\r\n\x1a\n") and len(content) >= 24:
        width, height = struct.unpack(">II", content[16:24])
    elif content[:6] in {b"GIF87a", b"GIF89a"} and len(content) >= 10:
        width, height = struct.unpack("<HH", content[6:10])
    elif content.startswith(b"\xff\xd8"):
        width, height = _jpeg_dimensions(content)
    return {
        "mime_type": mime_type,
        "sha256": hashlib.sha256(content).hexdigest(),
        "size": len(content),
        "width": width,
        "height": height,
    }


def _jpeg_dimensions(content: bytes) -> tuple[int, int]:
    index = 2
    while index + 9 < len(content):
        if content[index] != 0xFF:
            index += 1
            continue
        marker = content[index + 1]
        index += 2
        if marker in {0xD8, 0xD9}:
            continue
        if index + 2 > len(content):
            break
        length = int.from_bytes(content[index : index + 2], "big")
        if marker in {
            0xC0,
            0xC1,
            0xC2,
            0xC3,
            0xC5,
            0xC6,
            0xC7,
            0xC9,
            0xCA,
            0xCB,
            0xCD,
            0xCE,
            0xCF,
        } and index + 7 <= len(content):
            height = int.from_bytes(content[index + 3 : index + 5], "big")
            width = int.from_bytes(content[index + 5 : index + 7], "big")
            return width, height
        index += max(length, 2)
    return 0, 0


def prepare_local(text: str, image: dict[str, Any] | None = None) -> dict[str, Any]:
    normalized = re.sub(r"\s+", " ", text).strip()
    image_note = ""
    if image:
        dimensions = (
            f"{image.get('width')}×{image.get('height')}"
            if image.get("width") and image.get("height")
            else "尺寸未知"
        )
        image_note = f"关联图片：{image.get('mime_type', 'image')}，{dimensions}"
    content = "\n".join(item for item in (normalized, image_note) if item)
    return {
        "title": first_line(normalized, "图片灵感" if image else "未命名灵感"),
        "summary": summarize(normalized or image_note),
        "content": content,
        "tags": tags(content),
    }


def discover_relations(
    new_node: dict[str, Any],
    existing_nodes: list[dict[str, Any]],
    limit: int = 4,
) -> list[dict[str, Any]]:
    new_text = " ".join(
        [
            str(new_node.get("title", "")),
            str(new_node.get("content", "")),
            " ".join(new_node.get("tags", [])),
        ]
    )
    new_terms = set(tokenize(new_text))
    new_concepts = concepts(new_text)
    if not new_terms and not new_concepts:
        return []
    candidates: list[dict[str, Any]] = []
    for node in existing_nodes:
        old_text = " ".join(
            [
                str(node.get("title", "")),
                str(node.get("content", "")),
                " ".join(node.get("tags", [])),
            ]
        )
        old_terms = set(tokenize(old_text))
        old_concepts = concepts(old_text)
        if not old_terms and not old_concepts:
            continue
        shared = new_terms & old_terms
        shared_concepts = new_concepts & old_concepts
        lexical_score = len(shared) / max(1, len(new_terms | old_terms))
        score = max(lexical_score, 0.22 * len(shared_concepts))
        if not shared and not shared_concepts:
            continue
        if not shared_concepts and score < 0.035:
            continue
        conflict_new = any(marker in new_text for marker in CONFLICT_MARKERS)
        conflict_old = any(marker in old_text for marker in CONFLICT_MARKERS)
        concept_summary = "、".join(sorted(shared_concepts)[:3])
        shared_summary = "、".join(sorted(shared)[:3])
        if conflict_new != conflict_old:
            relation_type = "tension"
            reason = f"两者共享“{concept_summary or shared_summary}”，且一方强调冲突或限制"
        elif score >= 0.10:
            relation_type = "complementary"
            reason = f"两者围绕“{concept_summary or shared_summary}”提出可互补的角度"
        else:
            relation_type = "similar"
            reason = f"两者共享主题“{concept_summary or shared_summary}”"
        candidates.append(
            {
                "target_node_id": node["id"],
                "relation_type": relation_type,
                "confidence": round(min(0.94, 0.48 + score), 3),
                "reason": reason,
            }
        )
    return sorted(candidates, key=lambda item: item["confidence"], reverse=True)[:limit]


def local_expand(node: dict[str, Any]) -> dict[str, Any]:
    title = str(node.get("title") or "这个灵感")
    node_tags = list(node.get("tags") or [])
    trace = "、".join(node_tags[:3]) or "核心主题"
    return {
        "title": f"深化：{title}"[:80],
        "summary": f"围绕“{title}”继续拆解目标、证据、反例与最小验证动作。",
        "content": (
            f"围绕“{title}”可以沿三个方向继续推进：\n"
            f"1. 明确 {trace} 的关键假设；\n"
            "2. 寻找能支持或反驳假设的真实证据；\n"
            "3. 设计一个可在 48 小时内完成的最小验证动作。"
        ),
        "tags": list(dict.fromkeys([*node_tags[:5], "深化", "验证"]))[:8],
        "model": "local-fallback",
    }
