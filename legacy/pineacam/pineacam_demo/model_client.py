from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any


class ExternalModel:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: int = 75,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    @classmethod
    def from_environment(cls) -> ExternalModel:
        return cls(
            base_url=os.getenv("WEAVEMIND_LLM_BASE_URL", ""),
            api_key=os.getenv("WEAVEMIND_LLM_API_KEY", ""),
            model=os.getenv("WEAVEMIND_LLM_MODEL", ""),
            timeout_seconds=int(os.getenv("WEAVEMIND_LLM_TIMEOUT", "75")),
        )

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.api_key and self.model)

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "mode": "external" if self.enabled else "local-fallback",
            "model": self.model or "local-analytic",
            "provider": self.base_url or "offline",
        }

    def prepare(
        self,
        text: str,
        local_result: dict[str, Any],
        image_data_url: str | None,
    ) -> tuple[dict[str, Any], str, str | None]:
        if not self.enabled:
            return local_result, "local-fallback", None
        prompt = (
            "你是个人灵感知识助手。请把输入整理为严格 JSON，字段为 "
            "title（80字内）、summary（180字内）、content（保留关键含义，可补充结构）、"
            "tags（最多8个中文短标签）。不要输出 Markdown 或额外说明。"
        )
        content: str | list[dict[str, Any]] = text
        if image_data_url:
            content = [
                {"type": "text", "text": text or "请理解这张图片并提炼灵感。"},
                {"type": "image_url", "image_url": {"url": image_data_url}},
            ]
        try:
            response = self._chat(
                [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": content},
                ]
            )
            parsed = self._parse_json(response)
            response_tags = parsed.get("tags")
            if not isinstance(response_tags, list):
                response_tags = local_result["tags"]
            prepared = {
                "title": str(parsed.get("title") or local_result["title"])[:80],
                "summary": str(parsed.get("summary") or local_result["summary"])[:280],
                "content": str(parsed.get("content") or local_result["content"]),
                "tags": [
                    str(item)[:24]
                    for item in response_tags[:8]
                    if str(item).strip()
                ],
            }
            return prepared, self.model, None
        except Exception as error:
            return local_result, "local-fallback", str(error)[:300]

    def expand(
        self,
        node: dict[str, Any],
        related_nodes: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], str, str | None]:
        from pineacam_demo.local_ai import local_expand

        fallback = local_expand(node)
        if not self.enabled or node.get("privacy_level") == "L3":
            return fallback, "local-fallback", None
        prompt = (
            "你是负责深化灵感的个人研究助手。基于中心节点和相关节点，输出严格 JSON："
            "title、summary、content、tags。内容必须可追溯到给定上下文，"
            "明确下一步最小验证动作。不要输出 Markdown。"
        )
        payload = {
            "center_node": {
                "title": node.get("title"),
                "content": node.get("content"),
                "tags": node.get("tags"),
            },
            "related_nodes": [
                {"title": item.get("title"), "summary": item.get("summary")}
                for item in related_nodes[:5]
            ],
        }
        try:
            response = self._chat(
                [
                    {"role": "system", "content": prompt},
                    {
                        "role": "user",
                        "content": json.dumps(payload, ensure_ascii=False),
                    },
                ]
            )
            parsed = self._parse_json(response)
            response_tags = parsed.get("tags")
            if not isinstance(response_tags, list):
                response_tags = fallback["tags"]
            prepared = {
                "title": str(parsed.get("title") or fallback["title"])[:80],
                "summary": str(parsed.get("summary") or fallback["summary"])[:280],
                "content": str(parsed.get("content") or fallback["content"]),
                "tags": [
                    str(item)[:24]
                    for item in response_tags[:8]
                    if str(item).strip()
                ],
            }
            return prepared, self.model, None
        except Exception as error:
            return fallback, "local-fallback", str(error)[:300]

    def discover_relations(
        self,
        prepared: dict[str, Any],
        existing_nodes: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], str, str | None]:
        from pineacam_demo.local_ai import discover_relations

        fallback = discover_relations(
            {
                "id": "new",
                "title": prepared["title"],
                "content": prepared["content"],
                "tags": prepared["tags"],
            },
            existing_nodes,
        )
        if not self.enabled:
            return fallback, "local-analytic", None
        allowed_ids = {str(node["id"]) for node in existing_nodes}
        prompt = (
            "你是个人知识图谱的关系判断器。根据新节点和历史节点，判断值得直接写入图数据库的边。"
            "输出严格 JSON：{\"relations\":[{\"target_node_id\":\"...\","
            "\"relation_type\":\"similar|complementary|tension|causal|fusible|"
            "hypernym|evolves_to|supports|contradicts|derived_from|supersedes\","
            "\"confidence\":0到1,\"reason\":\"简短依据\"}]}。最多8条，无关系返回空数组。"
        )
        payload = {
            "new_node": {
                "title": prepared["title"],
                "summary": prepared["summary"],
                "content": prepared["content"],
                "tags": prepared["tags"],
            },
            "nodes": [
                {
                    "id": node["id"],
                    "title": node["title"],
                    "summary": node["summary"],
                    "tags": node.get("tags", []),
                }
                for node in existing_nodes[:30]
            ],
        }
        try:
            response = self._chat(
                [
                    {"role": "system", "content": prompt},
                    {
                        "role": "user",
                        "content": json.dumps(payload, ensure_ascii=False),
                    },
                ]
            )
            parsed = self._parse_json(response)
            raw_relations = parsed.get("relations", [])
            if not isinstance(raw_relations, list):
                raise ValueError("relations must be a list")
            valid_types = {
                "similar",
                "complementary",
                "tension",
                "causal",
                "fusible",
                "hypernym",
                "evolves_to",
                "supports",
                "contradicts",
                "derived_from",
                "supersedes",
            }
            relations = []
            for item in raw_relations[:8]:
                if not isinstance(item, dict):
                    continue
                target_id = str(item.get("target_node_id") or "")
                relation_type = str(item.get("relation_type") or "")
                if target_id not in allowed_ids or relation_type not in valid_types:
                    continue
                relations.append(
                    {
                        "target_node_id": target_id,
                        "relation_type": relation_type,
                        "confidence": max(0.0, min(1.0, float(item.get("confidence", 0.7)))),
                        "reason": str(item.get("reason") or "AI 自动关系判断")[:300],
                    }
                )
            return relations, self.model, None
        except Exception as error:
            return fallback, "local-fallback", str(error)[:300]

    def _chat(self, messages: list[dict[str, Any]]) -> str:
        endpoint = (
            f"{self.base_url}/chat/completions"
            if self.base_url.endswith("/v1")
            else f"{self.base_url}/v1/chat/completions"
        )
        body = json.dumps(
            {
                "model": self.model,
                "messages": messages,
                "temperature": 0.2,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = urllib.request.Request(
            endpoint,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "WeaveMind-PineaCam-Demo/0.2",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read(500).decode("utf-8", errors="replace")
            raise RuntimeError(f"model HTTP {error.code}: {detail}") from error
        choices = payload.get("choices") or []
        if not choices:
            raise RuntimeError("model response has no choices")
        content = choices[0].get("message", {}).get("content", "")
        if isinstance(content, list):
            content = "".join(
                str(item.get("text", "")) for item in content if isinstance(item, dict)
            )
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("model response is empty")
        return content

    @staticmethod
    def _parse_json(content: str) -> dict[str, Any]:
        stripped = content.strip()
        if stripped.startswith("```"):
            stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
            stripped = re.sub(r"\s*```$", "", stripped)
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("model did not return a JSON object")
        parsed = json.loads(stripped[start : end + 1])
        if not isinstance(parsed, dict):
            raise ValueError("model JSON must be an object")
        return parsed
