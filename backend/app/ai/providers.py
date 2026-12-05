import json
import time
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.core.errors import AppError
from app.domain.privacy import PrivacyLevel


class ChatModel(Protocol):
    name: str

    async def generate_json(
        self,
        *,
        purpose: str,
        payload: dict[str, Any],
        privacy_level: PrivacyLevel,
    ) -> dict[str, Any]: ...


class LocalAnalyticModel:
    name = "local-analytic"
    provider = "local"

    async def generate_json(
        self,
        *,
        purpose: str,
        payload: dict[str, Any],
        privacy_level: PrivacyLevel,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        output = self._generate(purpose, payload)
        output["_provider_meta"] = {
            "provider": self.provider,
            "model": self.name,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "input_tokens": 0,
            "output_tokens": 0,
            "cost": 0.0,
            "fallback": True,
        }
        return output

    def _generate(self, purpose: str, payload: dict[str, Any]) -> dict[str, Any]:
        center = payload.get("center", {})
        title = center.get("title", "当前灵感")
        summary = center.get("content", "")
        mode = payload.get("task_type", "expand")
        if purpose == "Planner":
            return {
                "goal": f"围绕“{title}”执行 {mode}",
                "constraints": ["候选先行", "保留理由", "检查反例"],
            }
        if purpose == "QQCommandRouter":
            instruction = str(payload.get("instruction", "")).removeprefix("::")
            aliases = {
                "expand": ("发散", "扩展", "展开"),
                "deepen": ("深化", "深挖", "深入", "拆解"),
                "critique": ("批判", "批评", "审查", "风险", "反例"),
                "fusion": ("融合", "合并", "组合"),
                "research": ("研究", "调研", "生成报告"),
            }
            action = next(
                (
                    action
                    for action, words in aliases.items()
                    if any(word in instruction for word in words)
                ),
                "unsupported",
            )
            available = payload.get("available_nodes", [])
            targets = [
                item.get("title", "")
                for item in available
                if isinstance(item, dict)
                and item.get("title")
                and str(item["title"]).casefold()
                in instruction.casefold()
            ]
            return {
                "action": action,
                "targets": list(dict.fromkeys(targets))[:5],
                "confidence": 0.78 if action != "unsupported" else 0.95,
            }
        if purpose == "RelationJudge":
            return {
                "relation_type": payload.get("proposed_relation_type", "similar"),
                "confidence": 0.80,
                "reason": "本地规则根据共享主题和冲突标记完成初筛",
            }
        if purpose == "TopicInducer":
            return {
                "topic": payload.get("proposed_topic", title),
                "confidence": 0.65,
            }
        if purpose == "Researcher":
            return {
                "summary": f"围绕“{title}”整理现有证据、主要争议和待验证问题。",
                "candidates": [
                    {
                        "title": f"{title}的验证研究方案",
                        "content": "定义研究边界、证据来源、验证指标与失败条件。",
                        "type": "Idea",
                        "relation_type": "evolves_to",
                        "confidence": 0.72,
                    }
                ],
                "open_questions": ["哪些证据可以证伪当前判断？"],
            }
        if purpose == "NoveltyReviewer":
            return {
                "novelty_score": 0.58,
                "duplicate_risk": 0.35,
                "reason": "当前方向具有组合价值，但需要与已有节点进一步区分。",
            }
        if purpose == "GrowthCritic":
            return {
                "continue_growth": True,
                "max_new_nodes": 1,
                "reason": "优先验证高价值方向，避免低相关扩展。",
            }
        if purpose == "FeasibilityReviewer":
            return {
                "feasibility_score": 0.64,
                "risks": ["验证成本需要控制", "需要明确可观察指标"],
                "minimum_test": "选择一个真实样本完成一周对照验证。",
            }
        if purpose == "CitationVerifier":
            return {
                "verified_citations": [],
                "unverified_claims": [],
                "note": "本地模式未发起外部检索，仅允许引用用户已有来源。",
            }
        if purpose == "DivergentThinker":
            if mode == "deepen":
                candidates = [
                    {
                        "title": f"{title}的关键机制与前置条件",
                        "content": "拆解该观点成立所需的核心机制、输入条件与可观察结果。",
                        "type": "Thought",
                        "relation_type": "complementary",
                        "confidence": 0.74,
                    }
                ]
            elif mode == "critique":
                candidates = [
                    {
                        "title": f"{title}的反例与失效边界",
                        "content": "记录一个最强反例，以及原观点需要修正的边界条件。",
                        "type": "Thought",
                        "relation_type": "tension",
                        "confidence": 0.78,
                    }
                ]
            else:
                candidates = [
                    {
                        "title": f"{title}的跨场景验证路径",
                        "content": f"将“{summary[:120]}”放入一个真实场景，观察它是否解决具体问题。",
                        "type": "Idea",
                        "relation_type": "complementary",
                        "confidence": 0.73,
                    },
                    {
                        "title": f"{title}的反例边界",
                        "content": "主动构造一个会让该观点失效的条件，并记录可观察信号。",
                        "type": "Thought",
                        "relation_type": "tension",
                        "confidence": 0.68,
                    },
                ]
            return {"candidates": candidates}
        if purpose == "Critic":
            return {
                "risks": [
                    "当前观点可能把相关性误认为因果关系。",
                    "缺少明确的验证指标与失败条件。",
                ],
                "test": "选择一个最小样本，比较有该机制与无该机制时的结果差异。",
            }
        if purpose == "FusionDesigner":
            return {
                "candidates": [
                    {
                        "title": f"{title}的融合原型",
                        "content": "把中心观点与批判步骤产生的验证条件组合成一个最小原型。",
                        "type": "Idea",
                        "relation_type": "fusible",
                        "confidence": 0.76,
                    }
                ]
            }
        if purpose == "Synthesizer":
            candidates = [
                *payload.get("candidates", []),
                *payload.get("fusion", {}).get("candidates", []),
            ]
            return {
                "summary": f"围绕“{title}”生成 {len(candidates)} 个可审核方向。",
                "candidates": candidates[:3],
                "next_action": payload.get("critic", {}).get("test", "选择最小样本完成验证"),
            }
        return {"output": summary[:300]}


class OpenAICompatibleModel:
    name = "openai-compatible"
    provider = "openai_compatible"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def generate_json(
        self,
        *,
        purpose: str,
        payload: dict[str, Any],
        privacy_level: PrivacyLevel,
    ) -> dict[str, Any]:
        if privacy_level == PrivacyLevel.L3:
            raise AppError(403, "privacy_external_blocked", "L3 内容禁止发送到外部模型")
        if not self.settings.ai_base_url or not self.settings.ai_model:
            raise AppError(503, "ai_not_configured", "外部模型未配置")
        headers = {"Content-Type": "application/json"}
        if self.settings.ai_api_key:
            headers["Authorization"] = f"Bearer {self.settings.ai_api_key}"
        started = time.perf_counter()
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{self.settings.ai_base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json={
                    "model": self.settings.ai_model,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                f"You are the {purpose} agent. Return a JSON object only. "
                                "Do not invent citations."
                            ),
                        },
                        {
                            "role": "user",
                            "content": json.dumps(payload, ensure_ascii=False),
                        },
                    ],
                },
            )
            response.raise_for_status()
            response_payload = response.json()
            content = response_payload["choices"][0]["message"]["content"]
            output = json.loads(content)
            usage = response_payload.get("usage") or {}
            output["_provider_meta"] = {
                "provider": self.provider,
                "model": self.settings.ai_model,
                "latency_ms": round((time.perf_counter() - started) * 1000),
                "input_tokens": int(usage.get("prompt_tokens", 0) or 0),
                "output_tokens": int(usage.get("completion_tokens", 0) or 0),
                "cost": 0.0,
                "fallback": False,
            }
            return output


def build_chat_model(settings: Settings) -> ChatModel:
    from app.ai.ensemble import build_ensemble

    return build_ensemble(settings)
