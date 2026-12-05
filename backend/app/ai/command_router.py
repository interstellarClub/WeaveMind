from dataclasses import dataclass
from typing import Any

from app.ai.providers import build_chat_model
from app.core.config import get_settings
from app.domain.privacy import PrivacyLevel

SUPPORTED_ACTIONS = {"expand", "deepen", "critique", "fusion", "research"}


@dataclass(frozen=True)
class CommandInterpretation:
    understood: bool
    action: str | None
    targets: list[str]
    reply: str | None = None
    confidence: float = 0.0
    model_output: dict[str, Any] | None = None


async def interpret_qq_command(
    text: str,
    nodes: list[dict[str, Any]],
) -> CommandInterpretation:
    payload = {
        "instruction": text,
        "available_nodes": [
            {
                "title": node.get("title", ""),
                "summary": str(node.get("content", ""))[:280],
            }
            for node in nodes[:80]
        ],
        "allowed_actions": {
            "expand": "发散、扩展或寻找新方向",
            "deepen": "深化、拆解机制或追问细节",
            "critique": "批判、找漏洞、反例或风险",
            "fusion": "融合两个或多个节点",
            "research": "研究、调研并形成报告",
        },
    }
    try:
        result = await build_chat_model(get_settings()).generate_json(
            purpose="QQCommandRouter",
            payload=payload,
            privacy_level=PrivacyLevel.L1,
        )
    except Exception:
        return _fallback_interpretation(text)
    action = str(result.get("action", "")).strip()
    targets = result.get("targets", [])
    if action not in SUPPORTED_ACTIONS:
        return CommandInterpretation(
            understood=False,
            action=None,
            targets=[],
            reply="不存在相应操作。可用操作：发散、深化、批判、融合、研究。",
            confidence=float(result.get("confidence", 0) or 0),
            model_output=result,
        )
    normalized_targets = (
        [str(item).strip() for item in targets if str(item).strip()]
        if isinstance(targets, list)
        else []
    )
    if not normalized_targets:
        return CommandInterpretation(
            understood=False,
            action=None,
            targets=[],
            reply="我已理解操作，但没有识别出要处理的节点，请补充节点标题。",
            confidence=float(result.get("confidence", 0) or 0),
            model_output=result,
        )
    return CommandInterpretation(
        understood=True,
        action=action,
        targets=normalized_targets[:5],
        confidence=float(result.get("confidence", 0) or 0),
        model_output=result,
    )


def _fallback_interpretation(text: str) -> CommandInterpretation:
    body = text.removeprefix("::").strip()
    aliases = {
        "发散": "expand",
        "扩展": "expand",
        "展开": "expand",
        "深化": "deepen",
        "深挖": "deepen",
        "批判": "critique",
        "批评": "critique",
        "融合": "fusion",
        "合并": "fusion",
        "研究": "research",
        "调研": "research",
    }
    for word, action in aliases.items():
        if body.startswith(word):
            target_text = body[len(word) :].strip(" ：:，,")
            targets = [
                item.strip()
                for item in target_text.replace("、", ",").split(",")
                if item.strip()
            ]
            return CommandInterpretation(
                understood=bool(targets),
                action=action if targets else None,
                targets=targets,
                reply=None if targets else "请补充要处理的节点标题。",
            )
    return CommandInterpretation(
        understood=False,
        action=None,
        targets=[],
        reply="不存在相应操作。可用操作：发散、深化、批判、融合、研究。",
    )
