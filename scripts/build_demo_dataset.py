#!/usr/bin/env python3
# ruff: noqa: E501
"""Build a self-contained bilingual demo dataset for WeaveMind.

The dataset is written to docs/demo/demo_dataset.json. Fingerprints and
relation scores are produced with the project's real algorithms so that the
demo numbers match the behaviour of the running system.

Run with:
    PYTHONPATH=backend uv run python scripts/build_demo_dataset.py
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from app.services.fingerprint_service import (
    FINGERPRINT_VERSION,
    LOCAL_EMBEDDING_MODEL,
    build_node_fingerprint,
)
from app.services.relation_scorer import (
    CALIBRATION_VERSION,
    SCORE_VERSION,
    relation_passes,
    score_relation_text,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "demo" / "demo_dataset.json"
OWNER_ID = "usr_3c07ce4f41524c1493cc13ca2698b032"
OWNER_NAME = "演示用户 / Demo Owner"
BASE_TIME = "2026-12-05T09:00:00+08:00"


def stamp(minute: int) -> str:
    from datetime import datetime, timedelta

    base = datetime.fromisoformat(BASE_TIME)
    return (base + timedelta(minutes=minute)).isoformat(timespec="seconds")


NODE_DEFS = [
    {
        "id": "demo_topic_knowledge",
        "type": "TopicRoot",
        "title": "个人知识管理",
        "title_en": "Personal knowledge management",
        "content": "围绕灵感捕获、组织、关联和复用形成的长期知识资产主题。",
        "content_en": "A long-term topic about capturing, organizing, linking and reusing personal knowledge assets.",
        "summary": "知识组织与主动关联的稳定主题锚点。",
        "tags": ["知识管理", "关系发现"],
        "origin": "ai",
        "created_minute": 1,
        "status": "active",
        "privacy": "L1",
        "quality": 0.88,
        "value": 0.86,
        "novelty": 0.54,
        "topic_fit": 0.98,
        "topic_key": "personal-knowledge-management",
        "topic_aliases": ["PKM", "知识管理"],
        "topic_stability": 0.91,
        "induction_source": "ai",
        "member_count": 6,
        "layout": [-320, -40],
        "color": "#7c6cff",
        "pinned": True,
    },
    {
        "id": "demo_topic_relation",
        "type": "TopicRoot",
        "title": "关系质量",
        "title_en": "Relation quality",
        "content": "关系评分、置信度校准、证据支持与质量门控的主题。",
        "content_en": "A topic about relation scoring, calibrated confidence, evidence support and quality gates.",
        "summary": "可解释评分与自动准入的机制主题。",
        "tags": ["关系发现", "证据"],
        "origin": "ai",
        "created_minute": 2,
        "status": "active",
        "privacy": "L1",
        "quality": 0.91,
        "value": 0.89,
        "novelty": 0.62,
        "topic_fit": 0.97,
        "topic_key": "relation-quality",
        "topic_aliases": ["评分质量", "关系评分"],
        "topic_stability": 0.86,
        "induction_source": "ai",
        "member_count": 4,
        "layout": [300, -190],
        "color": "#2f9e8f",
        "pinned": True,
    },
    {
        "id": "demo_topic_agent",
        "type": "TopicRoot",
        "title": "多智能体协作",
        "title_en": "Multi-agent collaboration",
        "content": "角色化 Agent 分工、并行 DAG 与证据回传构成的协作主题。",
        "content_en": "A topic about role-based agents, parallel DAGs and evidence feedback loops.",
        "summary": "把灵感推进到研究与方案的协作机制主题。",
        "tags": ["多智能体", "知识管理"],
        "origin": "ai",
        "created_minute": 3,
        "status": "active",
        "privacy": "L1",
        "quality": 0.84,
        "value": 0.87,
        "novelty": 0.71,
        "topic_fit": 0.95,
        "topic_key": "multi-agent-collaboration",
        "topic_aliases": ["Agent 协作", "智能体"],
        "topic_stability": 0.79,
        "induction_source": "ai",
        "member_count": 3,
        "layout": [330, 170],
        "color": "#d9873b",
        "pinned": False,
    },
    {
        "id": "demo_node_inspiration",
        "type": "Inspiration",
        "title": "知识库应主动发现矛盾",
        "title_en": "A knowledge base should surface contradictions",
        "content": "个人知识管理不应该只是分类，而应该主动发现想法之间的冲突与融合机会，并保留判断依据。",
        "content_en": "Personal knowledge management should not stop at classification. It should actively surface conflicts and fusion opportunities between ideas while preserving the evidence behind each judgement.",
        "summary": "新灵感：主动发现冲突与融合机会。",
        "tags": ["知识管理", "关系发现"],
        "origin": "qq",
        "created_minute": 5,
        "status": "active",
        "privacy": "L1",
        "quality": 0.82,
        "value": 0.88,
        "novelty": 0.74,
        "topic_fit": 0.91,
        "layout": [-120, -120],
        "color": None,
        "pinned": False,
        "source_ids": ["demo_src_text_001"],
        "evidence_count": 2,
    },
    {
        "id": "demo_node_viewpoint",
        "type": "Viewpoint",
        "title": "分类不等于理解",
        "title_en": "Classification is not understanding",
        "content": "单纯分类知识无法解释观点之间的因果和张力；目录结构只回答放在哪里，不回答为什么相关。",
        "content_en": "Classifying notes cannot explain causal or tension relations between viewpoints. A folder answers where an item belongs, not why two ideas are related.",
        "summary": "观点：分类只能组织，不能解释。",
        "tags": ["知识管理", "分类"],
        "origin": "user",
        "created_minute": 9,
        "status": "active",
        "privacy": "L1",
        "quality": 0.79,
        "value": 0.81,
        "novelty": 0.58,
        "topic_fit": 0.88,
        "layout": [-240, 80],
        "color": None,
        "pinned": False,
        "source_ids": ["demo_src_text_001"],
        "evidence_count": 1,
    },
    {
        "id": "demo_node_thought",
        "type": "Thought",
        "title": "关系需要可解释评分",
        "title_en": "Relations need explainable scores",
        "content": "自动关系需要关联度、置信度和证据支持指标；分数拆解必须可审计，不能只给一个黑箱结论。",
        "content_en": "Automatic relations need association, confidence and evidence-support metrics. The score breakdown must be auditable rather than a black-box verdict.",
        "summary": "思考：评分可解释才可信任。",
        "tags": ["关系发现", "证据"],
        "origin": "user",
        "created_minute": 13,
        "status": "active",
        "privacy": "L1",
        "quality": 0.90,
        "value": 0.84,
        "novelty": 0.63,
        "topic_fit": 0.94,
        "layout": [90, -80],
        "color": None,
        "pinned": False,
        "source_ids": ["demo_src_audio_004"],
        "evidence_count": 3,
    },
    {
        "id": "demo_node_fusion",
        "type": "Idea",
        "title": "张力—互补双通道看板",
        "title_en": "A tension-complementarity dual channel board",
        "content": "用互补关系推荐组合方向，用张力关系提醒取舍条件；两个通道共享同一份证据快照与评分拆解。",
        "content_en": "Use complementary relations to recommend combinations and tension relations to surface trade-offs. Both channels share one evidence snapshot and score breakdown.",
        "summary": "创意：把互补与张力分成两条决策通道。",
        "tags": ["知识管理", "多智能体"],
        "origin": "ai",
        "created_minute": 22,
        "status": "active",
        "privacy": "L1",
        "quality": 0.86,
        "value": 0.92,
        "novelty": 0.81,
        "topic_fit": 0.89,
        "generation_depth": 1,
        "layout": [90, 90],
        "color": None,
        "pinned": False,
        "source_ids": ["demo_src_text_001", "demo_src_pdf_002"],
        "evidence_count": 4,
    },
    {
        "id": "demo_node_agent",
        "type": "Idea",
        "title": "角色化 Agent 分工",
        "title_en": "Role-based agent division of labour",
        "content": "由 Planner、Retriever、Critic、Synthesizer 分阶段执行，任务步骤并行但写回图谱前统一过门控。",
        "content_en": "Planner, Retriever, Critic and Synthesizer execute in stages. Steps run in parallel, but all writes pass one admission gate before reaching the graph.",
        "summary": "创意：角色化分工并保证写回受控。",
        "tags": ["多智能体", "知识管理"],
        "origin": "ai",
        "created_minute": 26,
        "status": "active",
        "privacy": "L1",
        "quality": 0.83,
        "value": 0.85,
        "novelty": 0.69,
        "topic_fit": 0.92,
        "generation_depth": 1,
        "layout": [300, 80],
        "color": None,
        "pinned": False,
        "source_ids": ["demo_src_pdf_002"],
        "evidence_count": 2,
    },
    {
        "id": "demo_node_limit",
        "type": "Viewpoint",
        "title": "自动生成会稀释图谱质量",
        "title_en": "Automatic growth can dilute graph quality",
        "content": "如果没有预算、冷却和质量门控，自动生成的节点越多，检索噪音越大，长期图谱反而更难用。",
        "content_en": "Without budgets, cooldowns and quality gates, more automatically generated nodes create more retrieval noise and make the long-term graph harder to use.",
        "summary": "观点：生长必须有边界。",
        "tags": ["知识管理", "质量控制"],
        "origin": "user",
        "created_minute": 30,
        "status": "active",
        "privacy": "L2",
        "quality": 0.81,
        "value": 0.78,
        "novelty": 0.52,
        "topic_fit": 0.86,
        "layout": [-330, -180],
        "color": None,
        "pinned": False,
        "source_ids": [],
        "evidence_count": 1,
    },
    {
        "id": "demo_node_reference",
        "type": "Reference",
        "title": "《关系评分与证据回路》阅读笔记",
        "title_en": "Reading notes on relation scoring and evidence loops",
        "content": "来源文档摘录：关系判断应同时给出类型、理由、证据引用和分数拆解，并保留评分算法版本。",
        "content_en": "Source excerpt: a relation judgement should provide type, rationale, evidence citations and a score breakdown, together with the scoring algorithm version.",
        "summary": "资料：外部证据与评分版本要求。",
        "tags": ["关系发现", "证据"],
        "origin": "upload",
        "created_minute": 16,
        "status": "active",
        "privacy": "L1",
        "quality": 0.76,
        "value": 0.72,
        "novelty": 0.44,
        "topic_fit": 0.93,
        "layout": [250, -100],
        "color": None,
        "pinned": False,
        "source_ids": ["demo_src_pdf_002"],
        "material_ids": ["demo_mat_pdf_002"],
        "evidence_count": 5,
    },
    {
        "id": "demo_node_action",
        "type": "Idea",
        "title": "每周一次矛盾复盘",
        "title_en": "A weekly contradiction review",
        "content": "把研究结论转成每周一次的复盘动作：挑出三条张力关系，记录取舍结论和下一步验证。",
        "content_en": "Turn research conclusions into a weekly review: pick three tension relations, record the trade-off decision and the next validation step.",
        "summary": "行动方案：周期性复盘张力关系。",
        "tags": ["知识管理", "行动"],
        "origin": "ai",
        "created_minute": 38,
        "status": "active",
        "privacy": "L1",
        "quality": 0.80,
        "value": 0.88,
        "novelty": 0.61,
        "topic_fit": 0.84,
        "generation_depth": 2,
        "layout": [-150, 210],
        "color": None,
        "pinned": False,
        "source_ids": [],
        "evidence_count": 2,
    },
    {
        "id": "demo_node_privacy",
        "type": "Thought",
        "title": "L3 内容必须留在本地",
        "title_en": "L3 content must stay local",
        "content": "标记为禁止外传的内容不进入外部模型上下文，也不应出现在跨主题 Agent 检索结果里。",
        "content_en": "Content marked as local-only must not enter external model contexts or cross-topic agent retrieval results.",
        "summary": "约束：L3 隐私等级优先于任务便利。",
        "tags": ["隐私", "知识管理"],
        "origin": "user",
        "created_minute": 42,
        "status": "active",
        "privacy": "L3",
        "quality": 0.95,
        "value": 0.90,
        "novelty": 0.56,
        "topic_fit": 0.87,
        "layout": [-300, 230],
        "color": None,
        "pinned": False,
        "source_ids": [],
        "evidence_count": 1,
    },
]

RELATION_DEFS = [
    ("demo_node_inspiration", "demo_node_viewpoint", "complementary", 0.86, "两者分别提出主动发现与分类局限，组合后形成完整问题定义。", "Together they define the problem: active discovery plus the limits of classification.", "active"),
    ("demo_node_inspiration", "demo_node_thought", "similar", 0.82, "都要求系统给出可追溯的判断依据而非静态分类。", "Both demand traceable judgement rather than static classification.", "active"),
    ("demo_node_viewpoint", "demo_node_thought", "supports", 0.78, "分类无法解释关系，因此需要可解释评分作为补救机制。", "Since classification cannot explain relations, explainable scoring becomes the remedy.", "active"),
    ("demo_node_inspiration", "demo_node_fusion", "complementary", 0.92, "灵感提出目标，双通道看板给出实现结构，两者互补。", "The inspiration states the goal and the dual-channel board supplies the structure; they are complementary.", "active"),
    ("demo_node_thought", "demo_node_fusion", "supports", 0.85, "评分拆解为双通道决策提供可审计依据。", "Score breakdowns provide auditable evidence for both channels.", "active"),
    ("demo_node_agent", "demo_node_fusion", "fusible", 0.88, "角色化分工可以承载双通道看板的执行流程。", "Role-based agents can execute the dual-channel board workflow.", "active"),
    ("demo_node_limit", "demo_node_fusion", "tension", 0.90, "自动增长的便利与图谱质量边界之间存在取舍。", "A trade-off exists between growth convenience and graph quality.", "active"),
    ("demo_node_reference", "demo_node_thought", "derived_from", 0.76, "可解释评分的要求来自外部阅读材料的明确摘录。", "The scoring requirement comes from an explicit source excerpt.", "active"),
    ("demo_node_action", "demo_node_inspiration", "evolves_to", 0.81, "从问题定义演进到周期性验证动作。", "The problem definition evolves into a recurring validation action.", "active"),
    ("demo_node_privacy", "demo_node_agent", "tension", 0.72, "跨主题 Agent 检索与 L3 本地约束存在冲突条件。", "Cross-topic agent retrieval conflicts with the L3 local-only constraint.", "active"),
    ("demo_node_viewpoint", "demo_node_limit", "similar", 0.80, "两者都强调知识系统的结构边界会限制理解能力。", "Both stress that structural boundaries limit understanding.", "active"),
    ("demo_node_inspiration", "demo_node_action", "supersedes", 0.66, "早期泛化想法已被更具体的复盘方案取代。", "An early broad idea was superseded by a concrete review plan.", "archived"),
]

TOPIC_MEMBERSHIPS = [
    ("demo_node_inspiration", "demo_topic_knowledge", "primary"),
    ("demo_node_viewpoint", "demo_topic_knowledge", "primary"),
    ("demo_node_thought", "demo_topic_relation", "primary"),
    ("demo_node_fusion", "demo_topic_knowledge", "primary"),
    ("demo_node_fusion", "demo_topic_agent", "secondary"),
    ("demo_node_agent", "demo_topic_agent", "primary"),
    ("demo_node_limit", "demo_topic_knowledge", "secondary"),
    ("demo_node_reference", "demo_topic_relation", "primary"),
    ("demo_node_action", "demo_topic_knowledge", "secondary"),
    ("demo_node_privacy", "demo_topic_knowledge", "secondary"),
]

SOURCES = [
    {
        "id": "demo_src_text_001",
        "channel": "qq",
        "raw_text": "个人知识管理不应该只是分类，而应该主动发现想法之间的冲突与融合机会。",
        "privacy_level": "L1",
        "received_at": "2026-12-05T09:04:00+08:00",
        "latest_run": {"status": "succeeded", "pipeline_version": "ingest-v2"},
        "produced_nodes": ["demo_node_inspiration", "demo_node_viewpoint"],
    },
    {
        "id": "demo_src_pdf_002",
        "channel": "upload",
        "raw_text": "多智能体协作中的角色分工、证据引用与评分版本要求（PDF 抽取文本）。",
        "privacy_level": "L1",
        "received_at": "2026-12-05T09:15:00+08:00",
        "latest_run": {"status": "succeeded", "pipeline_version": "ingest-v2"},
        "produced_nodes": ["demo_node_reference", "demo_node_agent"],
    },
    {
        "id": "demo_src_image_003",
        "channel": "qq",
        "raw_text": "",
        "privacy_level": "L2",
        "received_at": "2026-12-05T09:18:00+08:00",
        "latest_run": {"status": "awaiting_label", "pipeline_version": "ingest-v2"},
        "produced_nodes": [],
    },
    {
        "id": "demo_src_audio_004",
        "channel": "qq",
        "raw_text": "关系评分必须可解释，分数拆解要能追溯到证据。",
        "privacy_level": "L1",
        "received_at": "2026-12-05T09:12:00+08:00",
        "latest_run": {"status": "succeeded", "pipeline_version": "asr-v1"},
        "produced_nodes": ["demo_node_thought"],
    },
    {
        "id": "demo_src_near_dup_005",
        "channel": "web",
        "raw_text": "个人知识管理不该只是分类，还应主动发现想法之间的冲突和融合机会。",
        "privacy_level": "L1",
        "received_at": "2026-12-05T09:20:00+08:00",
        "latest_run": {"status": "deduplicated", "pipeline_version": "ingest-v2"},
        "produced_nodes": [],
        "dedup_result": "SimHash 近似命中，复用 demo_node_inspiration 并补充来源",
    },
]

MATERIALS = [
    {
        "material_id": "demo_mat_image_003",
        "source_id": "demo_src_image_003",
        "filename": "whiteboard_sketch.png",
        "mime_type": "image/png",
        "detected_mime": "image/png",
        "media_type": "image",
        "size": 284_160,
        "scan_status": "clean",
        "url": "/api/v1/materials/demo_mat_image_003/download",
        "note_zh": "白板照片：矛盾与互补两条通道",
        "note_en": "Whiteboard sketch: the two channels",
    },
    {
        "material_id": "demo_mat_audio_004",
        "source_id": "demo_src_audio_004",
        "filename": "relation_score_note.ogg",
        "mime_type": "audio/ogg",
        "detected_mime": "audio/ogg",
        "media_type": "audio",
        "size": 164_864,
        "scan_status": "clean",
        "url": "/api/v1/materials/demo_mat_audio_004/download",
        "note_zh": "语音备注：关系评分必须可解释",
        "note_en": "Voice note: relation scores must be explainable",
    },
    {
        "material_id": "demo_mat_pdf_002",
        "source_id": "demo_src_pdf_002",
        "filename": "agent_evidence_loops.pdf",
        "mime_type": "application/pdf",
        "detected_mime": "application/pdf",
        "media_type": "document",
        "size": 1_243_136,
        "scan_status": "clean",
        "url": "/api/v1/materials/demo_mat_pdf_002/download",
        "note_zh": "文档：多智能体证据回路（文本已抽取进节点）",
        "note_en": "Document: multi-agent evidence loops (text extracted into a node)",
    },
]

TASK_STEPS = {
    "research": ["Planner", "Retriever", "Researcher", "Critic", "Synthesizer"],
    "fusion": ["Planner", "Retriever", "FusionDesigner", "FeasibilityReviewer"],
    "deepen": ["Planner", "Retriever", "DivergentThinker", "Critic"],
    "critique": ["Planner", "Retriever", "Critic"],
    "expand": ["Planner", "Retriever", "DivergentThinker"],
}


def build_tasks() -> list[dict]:
    specs = [
        ("demo_task_research", "research", "succeeded", 6, "围绕「知识库应主动发现矛盾」生成带证据的研究报告", "Generate an evidence-backed research report around proactive contradiction discovery", "demo_report_research"),
        ("demo_task_fusion", "fusion", "running", 24, "把双通道看板与角色化 Agent 组合成可执行方案", "Combine the dual-channel board with role-based agents into an executable plan", None),
        ("demo_task_deepen", "deepen", "queued", 31, "深化关系评分中的矛盾惩罚条件", "Deepen the contradiction-penalty conditions in relation scoring", None),
        ("demo_task_critique", "critique", "failed", 35, "批判每周矛盾复盘的可执行性", "Critique the feasibility of the weekly contradiction review", None),
        ("demo_task_expand", "expand", "cancelled", 40, "扩展个人知识管理的相邻方向", "Explore adjacent directions of personal knowledge management", None),
    ]
    tasks = []
    for task_id, task_type, status, minute, instruction, instruction_en, report_id in specs:
        steps = []
        for index, role in enumerate(TASK_STEPS[task_type]):
            if status == "succeeded":
                step_status = "succeeded"
            elif status == "running":
                step_status = "succeeded" if index < 2 else "queued"
            elif status == "failed":
                step_status = "succeeded" if index < 2 else "failed"
            elif status == "cancelled":
                step_status = "cancelled"
            else:
                step_status = "queued"
            steps.append(
                {
                    "step_id": f"{task_id}_step_{index + 1}",
                    "step_key": f"{role.lower()}_{index + 1}",
                    "agent_role": role,
                    "status": step_status,
                    "output_ref": {"summary_zh": f"{role} 阶段输出", "summary_en": f"Output of {role}"},
                    "retry_count": 1 if step_status == "failed" else 0,
                    "error_summary": "model timeout" if step_status == "failed" else None,
                }
            )
        tasks.append(
            {
                "id": task_id,
                "type": task_type,
                "status": status,
                "priority": 1,
                "payload_json": {
                    "input_text": instruction,
                    "input_text_en": instruction_en,
                    "entrypoint": "web",
                    "context": {"center_node_ids": ["demo_node_inspiration"]},
                    "options": {"max_depth": 1, "max_nodes": 3, "allow_external_model": False},
                },
                "result_json": {"report_id": report_id} if report_id else {},
                "retry_count": 1 if status == "failed" else 0,
                "max_retries": 3,
                "created_at": stamp(minute),
                "started_at": stamp(minute + 1) if status != "queued" else None,
                "completed_at": stamp(minute + 6) if status == "succeeded" else None,
                "last_error_code": "model_timeout" if status == "failed" else None,
                "last_error_summary": "外部模型超时，任务可在任务中心重试" if status == "failed" else None,
                "steps": steps,
            }
        )
    return tasks


SAMPLE_REPORT = """# 让知识图谱主动发现矛盾：研究报告

## 1. 研究问题
个人知识管理如何从事后检索转向主动发现想法之间的冲突与融合机会？

## 2. 研究边界
仅使用本地知识图谱与用户提供的来源，不引用未经核验的外部资料。

## 3. 已有灵感
- 知识库应主动发现矛盾
- 分类不等于理解
- 关系需要可解释评分

## 4. 关键概念
关联度、校准置信度、张力关系、互补关系、证据快照。

## 5. 证据与引用
引用来源 `demo_src_pdf_002` 的“评分版本要求”段落；证据快照 `demo_snapshot_001`。

## 6. 争议与不同观点
自动增长会稀释图谱质量，必须先有预算、冷却和质量门控。

## 7. 创新方向
张力—互补双通道看板：互补通道推荐组合，张力通道暴露取舍条件。

## 8. 局限与风险
样本量偏小；置信度当前使用 heuristic-v1；L3 内容不进入外发任务。

## 9. 最小可验证下一步
连续四周执行“每周一次矛盾复盘”，记录三条张力关系及取舍结论。

## 10. 引用与证据快照
evidence_snapshot_id: demo_snapshot_001 · score_version: relation-score-v2 · calibration_version: heuristic-v1
"""

REPORTS = [
    {
        "id": "demo_report_research",
        "task_id": "demo_task_research",
        "title": "主动发现矛盾的知识图谱：研究报告 / Research report on proactive contradiction discovery",
        "format": "markdown",
        "status": "ready",
        "created_at": stamp(12),
        "content": SAMPLE_REPORT,
        "citations": [
            {
                "id": "demo_cite_001",
                "source_id": "demo_src_pdf_002",
                "citation_key": "[1]",
                "quote_ref": "关系判断应同时给出类型、理由、证据引用和分数拆解",
                "locator": "第 2 节",
                "citation_type": "user_source",
            }
        ],
        "evidence_snapshot_id": "demo_snapshot_001",
    },
    {
        "id": "demo_report_fusion",
        "task_id": "demo_task_fusion",
        "title": "张力—互补双通道看板：初步方案 / Dual-channel board: preliminary plan",
        "format": "markdown",
        "status": "ready",
        "created_at": stamp(29),
        "content": "# 张力—互补双通道看板\n\n互补通道输出组合建议，张力通道输出取舍条件；两者共享证据快照与评分拆解。\n\n下一步：用四周复盘验证张力关系是否真的改变了决策。\n",
        "citations": [],
        "evidence_snapshot_id": "demo_snapshot_002",
    },
]

EVENTS = [
    ("demo_evt_001", 1, "topic.created", 2, "创建主题根节点：个人知识管理"),
    ("demo_evt_002", 2, "topic.created", 3, "创建主题根节点：关系质量"),
    ("demo_evt_003", 3, "node.created", 5, "新节点：知识库应主动发现矛盾"),
    ("demo_evt_004", 4, "node.created", 9, "新节点：分类不等于理解"),
    ("demo_evt_005", 5, "relation.created", 14, "自动关系通过门控：complementary"),
    ("demo_evt_006", 6, "node.created", 13, "新节点：关系需要可解释评分"),
    ("demo_evt_007", 7, "relation.created", 15, "自动关系通过门控：similar"),
    ("demo_evt_008", 8, "growth.suppressed", 21, "抑制低新颖度候选：重复度 0.88"),
    ("demo_evt_009", 9, "task.created", 6, "研究任务创建：demo_task_research"),
    ("demo_evt_010", 10, "task.completed", 12, "研究任务完成"),
    ("demo_evt_011", 11, "report.ready", 12, "报告就绪：主动发现矛盾的知识图谱"),
    ("demo_evt_012", 12, "node.created", 22, "AI 生成节点：张力—互补双通道看板"),
    ("demo_evt_013", 13, "relation.created", 24, "自动关系通过门控：fusible"),
    ("demo_evt_014", 14, "node.updated", 30, "人工修改节点：自动生成会稀释图谱质量"),
    ("demo_evt_015", 15, "relation.archived", 31, "人工归档关系：supersedes"),
    ("demo_evt_016", 16, "growth.suppressed", 33, "抑制超预算候选：单主题每日上限 10"),
    ("demo_evt_017", 17, "task.failed", 41, "任务失败：model timeout"),
]


def build_nodes() -> list[dict]:
    nodes = []
    # A shared anchor sentence keeps the demo relations semantically realistic
    # under the project's real hash-embedding scorer.
    anchor_zh = "知识管理需要主动发现关系、证据与取舍条件。"
    anchor_en = "Knowledge management needs to surface relations, evidence and trade-offs."
    for definition in NODE_DEFS:
        content = definition["content"]
        content_en = definition["content_en"]
        tags = list(definition["tags"])
        source_ids = list(definition.get("source_ids", []))
        if definition["type"] != "TopicRoot":
            content += anchor_zh
            content_en += anchor_en
            if "知识管理" not in tags:
                tags.append("知识管理")
            if definition["id"] == "demo_node_privacy":
                content += "跨主题检索必须遵守本地约束与人工控制。"
                content_en += " Cross-topic retrieval must respect local-only constraints and human control."
            if definition["id"] in {
                "demo_node_viewpoint",
                "demo_node_thought",
                "demo_node_fusion",
                "demo_node_action",
            } and "demo_src_text_001" not in source_ids:
                source_ids.append("demo_src_text_001")
            if definition["id"] in {
                "demo_node_agent",
                "demo_node_reference",
            } and "demo_src_pdf_002" not in source_ids:
                source_ids.append("demo_src_pdf_002")
        fingerprint = build_node_fingerprint(
            title=definition["title"],
            content=content,
            tags=tags,
        )
        node = {
            "node_id": definition["id"],
            "owner_id": OWNER_ID,
            "schema_version": 2,
            "type": definition["type"],
            "language": "zh",
            "title": definition["title"],
            "title_en": definition["title_en"],
            "content": content,
            "content_en": content_en,
            "content_summary": definition["summary"],
            "entity_tags": tags,
            "status": definition["status"],
            "origin": definition["origin"],
            "generation_depth": definition.get("generation_depth", 0),
            "privacy_level": definition["privacy"],
            "quality_score": definition["quality"],
            "value_score": definition["value"],
            "novelty_score": definition["novelty"],
            "topic_fit_score": definition["topic_fit"],
            "manual_override": False,
            "status_reason": "",
            "primary_source_id": (source_ids or [None])[0],
            "source_count": len(source_ids),
            "evidence_count": definition.get("evidence_count", 0),
            "source_ids": source_ids,
            "material_ids": definition.get("material_ids", []),
            "material_refs": [],
            "embedding_model": LOCAL_EMBEDDING_MODEL,
            "content_hash": fingerprint.content_hash,
            "simhash64": fingerprint.simhash64,
            "fingerprint_version": FINGERPRINT_VERSION,
            "created_at": stamp(definition["created_minute"]),
            "updated_at": stamp(definition["created_minute"] + 4),
            "version": 1,
            "created_by": "demo.owner",
            "updated_by": None,
            "last_manual_edit_at": None,
            "manual_edit_count": 0,
            "attributes": {"scenario": "knowledge-graph-contradiction"},
            "topic_key": definition.get("topic_key"),
            "topic_aliases": definition.get("topic_aliases", []),
            "member_count": definition.get("member_count", 0),
            "topic_stability": definition.get("topic_stability", 0.5),
            "induction_source": definition.get("induction_source"),
            "layout_x": definition["layout"][0],
            "layout_y": definition["layout"][1],
            "display_color": definition["color"],
            "display_pinned": definition["pinned"],
        }
        nodes.append(node)
    return nodes


def build_relations(nodes: list[dict]) -> list[dict]:
    by_id = {node["node_id"]: node for node in nodes}
    relations = []
    for index, (source_id, target_id, relation_type, model_confidence, reason_zh, reason_en, status) in enumerate(RELATION_DEFS, start=1):
        source = by_id[source_id]
        target = by_id[target_id]
        score = score_relation_text(
            SimpleNamespace(
                title=source["title"],
                content=source["content"],
                entity_tags=source["entity_tags"],
                source_ids=source["source_ids"],
            ),
            target_title=target["title"],
            target_content=target["content"],
            target_tags=target["entity_tags"],
            target_source_ids=target["source_ids"],
            relation_type=relation_type,
            model_confidence=model_confidence,
        )
        passed = relation_passes(score, relation_type)
        if status == "active" and not passed:
            raise RuntimeError(
                f"demo relation {source_id}->{target_id} ({relation_type}) did not pass the gate: {score}"
            )
        relations.append(
            {
                "relation_id": f"demo_rel_{index:03d}",
                "source_node_id": source_id,
                "target_node_id": target_id,
                "relation_type": relation_type,
                "status": status,
                "confidence": score.confidence,
                "association_score": score.association_score,
                "semantic_similarity": score.semantic_similarity,
                "lexical_similarity": score.lexical_similarity,
                "topic_cohesion": score.topic_cohesion,
                "evidence_support": score.evidence_support,
                "graph_support": score.graph_support,
                "model_confidence": score.model_confidence,
                "contradiction_penalty": score.contradiction_penalty,
                "score_version": SCORE_VERSION,
                "calibration_version": CALIBRATION_VERSION,
                "origin": "automatic" if status == "active" else "manual",
                "manual_override": status != "active",
                "activity_weight": 0.9 if status == "active" else 0.3,
                "evidence_refs": [f"demo_snapshot_{index:03d}"],
                "reason": reason_zh,
                "reason_en": reason_en,
                "gate_passed": passed,
                "created_by": "demo.owner",
                "created_at": stamp(10 + index),
                "updated_at": stamp(11 + index),
                "version": 1,
            }
        )
    return relations


def build_dataset() -> dict:
    nodes = build_nodes()
    relations = build_relations(nodes)
    return {
        "meta": {
            "dataset_id": "weavemind-demo-2026-12-05",
            "version": "1.0",
            "generated_at": "2026-12-05T11:00:00+08:00",
            "scenario_zh": "个人知识管理：主动发现矛盾与融合机会",
            "scenario_en": "Personal knowledge management: surfacing contradictions and fusion opportunities",
            "owner_id": OWNER_ID,
            "owner_name": OWNER_NAME,
            "note_zh": "所有 ID 以 demo_ 开头，便于导入后识别与清理；分数由项目真实评分函数生成。",
            "note_en": "All IDs begin with demo_ for easy identification and cleanup; scores come from the project's real scoring functions.",
            "counts": {
                "nodes": len(nodes),
                "relations": len(relations),
                "topics": sum(1 for node in nodes if node["type"] == "TopicRoot"),
                "sources": len(SOURCES),
                "materials": len(MATERIALS),
                "tasks": 5,
                "reports": len(REPORTS),
                "events": len(EVENTS),
                "growth_suppressions": 4,
                "commitments": 2,
                "qq_messages": 6,
            },
        },
        "nodes": nodes,
        "relations": relations,
        "topic_memberships": [
            {
                "node_id": node_id,
                "topic_id": topic_id,
                "membership_role": role,
                "relation_type": "topic_membership",
            }
            for node_id, topic_id, role in TOPIC_MEMBERSHIPS
        ],
        "sources": SOURCES,
        "materials": MATERIALS,
        "tasks": build_tasks(),
        "reports": REPORTS,
        "events": [
            {
                "event_id": event_id,
                "sequence": sequence,
                "type": event_type,
                "task_id": None,
                "timestamp": stamp(minute),
                "payload": {"summary": summary, "demo": True},
            }
            for event_id, sequence, event_type, minute, summary in EVENTS
        ],
        "growth_policy": {
            "max_nodes_per_run": 3,
            "max_relations_per_run": 5,
            "max_autonomous_depth": 1,
            "max_user_depth": 2,
            "min_association_score": 0.72,
            "min_value_score": 0.55,
            "max_redundancy": 0.80,
            "daily_node_limit": 30,
            "daily_topic_node_limit": 10,
            "node_cooldown_hours": 24,
            "topic_cooldown_hours": 6,
            "max_direct_children": 5,
            "quality_pause_threshold": 0.60,
            "inactive_archive_days": 30,
        },
        "growth_suppressions": [
            {
                "id": "demo_sup_001",
                "center_node_id": "demo_node_fusion",
                "topic_id": "demo_topic_knowledge",
                "title": "知识管理系统应该内置日历视图",
                "content": "与当前主题相关性不足，且缺少证据支持。",
                "reason": "low_topic_fit_and_evidence",
                "reason_zh": "主题契合度低且缺少证据支持",
                "association_score": 0.41,
                "confidence": 0.36,
                "value_score": 0.38,
                "contradiction_penalty": 0.0,
                "score_version": SCORE_VERSION,
                "calibration_version": CALIBRATION_VERSION,
                "model_versions": {"local": "local-analytic-v1"},
                "prompt_version": "growth-candidate-v2",
                "status": "suppressed",
                "created_at": stamp(21),
            },
            {
                "id": "demo_sup_002",
                "center_node_id": "demo_node_inspiration",
                "topic_id": "demo_topic_knowledge",
                "title": "个人知识管理不应该只是分类",
                "content": "与已有节点高度近似，按指纹级联复用来源。",
                "reason": "near_duplicate_reused",
                "reason_zh": "SimHash 近似命中，复用已有节点",
                "association_score": 0.88,
                "confidence": 0.91,
                "value_score": 0.22,
                "contradiction_penalty": 0.0,
                "score_version": SCORE_VERSION,
                "calibration_version": CALIBRATION_VERSION,
                "model_versions": {"local": "local-hash-64-v1"},
                "prompt_version": None,
                "status": "suppressed",
                "created_at": stamp(20),
            },
            {
                "id": "demo_sup_003",
                "center_node_id": "demo_node_agent",
                "topic_id": "demo_topic_agent",
                "title": "为 Agent 增加随机诗歌生成角色",
                "content": "超过单主题每日上限 10 个节点。",
                "reason": "daily_topic_budget_exceeded",
                "reason_zh": "超过单主题每日新增节点上限",
                "association_score": 0.57,
                "confidence": 0.44,
                "value_score": 0.49,
                "contradiction_penalty": 0.0,
                "score_version": SCORE_VERSION,
                "calibration_version": CALIBRATION_VERSION,
                "model_versions": {"local": "local-analytic-v1"},
                "prompt_version": "growth-candidate-v2",
                "status": "suppressed",
                "created_at": stamp(33),
            },
            {
                "id": "demo_sup_004",
                "center_node_id": "demo_node_limit",
                "topic_id": "demo_topic_knowledge",
                "title": "完全自动化的知识编辑器",
                "content": "与 L3 本地约束和人工控制观点冲突。",
                "reason": "contradiction_penalty",
                "reason_zh": "矛盾惩罚过高，未通过质量门控",
                "association_score": 0.62,
                "confidence": 0.28,
                "value_score": 0.51,
                "contradiction_penalty": 0.40,
                "score_version": SCORE_VERSION,
                "calibration_version": CALIBRATION_VERSION,
                "model_versions": {"local": "local-analytic-v1"},
                "prompt_version": "growth-candidate-v2",
                "status": "suppressed",
                "created_at": stamp(37),
            },
        ],
        "model_invocations": [
            {
                "id": "demo_model_001",
                "purpose": "relation_classification",
                "models": ["model-a", "model-b"],
                "agreement": 0.86,
                "confidence_adjustment": 1.0,
                "privacy_level": "L1",
                "latency_ms": 1240,
                "created_at": stamp(14),
            },
            {
                "id": "demo_model_002",
                "purpose": "topic_induction",
                "models": ["model-a", "model-b"],
                "agreement": 0.71,
                "confidence_adjustment": 0.75,
                "privacy_level": "L1",
                "latency_ms": 980,
                "created_at": stamp(19),
            },
            {
                "id": "demo_model_003",
                "purpose": "fusion_planning",
                "models": ["local-analytic"],
                "agreement": None,
                "confidence_adjustment": 1.0,
                "privacy_level": "L2",
                "latency_ms": 210,
                "created_at": stamp(28),
            },
        ],
        "commitments": [
            {
                "id": "demo_commitment_001",
                "description": "每周五复盘三条张力关系，并记录取舍结论",
                "description_en": "Review three tension relations every Friday and record trade-off decisions",
                "due_at": "2026-12-11T18:00:00+08:00",
                "status": "open",
                "reminder_sent_at": None,
                "revisit_count": 0,
                "created_at": stamp(39),
            },
            {
                "id": "demo_commitment_002",
                "description": "验证 L3 节点不会进入外部模型上下文",
                "description_en": "Verify that L3 nodes never enter an external model context",
                "due_at": "2026-12-08T18:00:00+08:00",
                "status": "in_progress",
                "reminder_sent_at": stamp(43),
                "revisit_count": 1,
                "last_revisit_note": "已用本地规则模型完成一次子图过滤检查",
                "created_at": stamp(42),
            },
        ],
        "qq_messages": [
            {
                "id": "demo_qq_001",
                "direction": "inbound",
                "text": "个人知识管理不应该只是分类，而应该主动发现想法之间的冲突与融合机会。",
                "timestamp": stamp(4),
                "status": "accepted",
                "note_zh": "快速回执任务号，随后进入 Web 图谱",
            },
            {
                "id": "demo_qq_002",
                "direction": "outbound",
                "text": "已收到，正在整理内容。任务编号：demo_task_ingest_001",
                "timestamp": stamp(5),
                "status": "delivered",
            },
            {
                "id": "demo_qq_003",
                "direction": "inbound",
                "media_type": "image",
                "text": "",
                "timestamp": stamp(18),
                "status": "awaiting_label",
                "note_zh": "媒体先到，等待文字标签后接入图谱",
            },
            {
                "id": "demo_qq_004",
                "direction": "inbound",
                "text": "::发散 个人知识管理",
                "timestamp": stamp(25),
                "status": "accepted",
            },
            {
                "id": "demo_qq_005",
                "direction": "inbound",
                "text": "::研究 矛盾关系",
                "timestamp": stamp(27),
                "status": "accepted",
            },
            {
                "id": "demo_qq_006",
                "direction": "outbound",
                "text": "研究已完成：已生成带证据快照的报告，链接有效期 7 天。",
                "timestamp": stamp(44),
                "status": "delivered",
                "note_zh": "通过 Outbox 投递，失败可重试且不重算 AI 任务",
            },
        ],
        "walkthrough": [
            {
                "step": 1,
                "title_zh": "图谱首页",
                "title_en": "Graph home",
                "detail_zh": "打开 #/graph，搜索“知识管理”，观察节点高亮与 12 条关系。",
                "detail_en": "Open #/graph, search for 知识管理 and watch nodes highlight across 12 relations.",
            },
            {
                "step": 2,
                "title_zh": "关系评分",
                "title_en": "Relation scoring",
                "detail_zh": "点击 demo_node_agent → demo_node_fusion 的 fusible 边（demo_rel_006），查看完整分项分数与理由。",
                "detail_en": "Open the fusible edge demo_rel_006 from demo_node_agent to demo_node_fusion to inspect the score breakdown.",
            },
            {
                "step": 3,
                "title_zh": "主题中心",
                "title_en": "Topic center",
                "detail_zh": "打开 #/topics，展示三个 TopicRoot 与成员归属。",
                "detail_en": "Open #/topics to show three topic roots and their memberships.",
            },
            {
                "step": 4,
                "title_zh": "任务与报告",
                "title_en": "Tasks and reports",
                "detail_zh": "打开 #/tasks 查看五种任务状态，再到 #/reports 下载研究报告。",
                "detail_en": "Open #/tasks for five task states, then #/reports to download the research report.",
            },
            {
                "step": 5,
                "title_zh": "质量与生长",
                "title_en": "Quality and growth",
                "detail_zh": "打开 #/quality 与 #/growth，查看被抑制候选与预算边界。",
                "detail_en": "Open #/quality and #/growth to inspect suppressed candidates and budget boundaries.",
            },
            {
                "step": 6,
                "title_zh": "演化与 QQ",
                "title_en": "Evolution and QQ",
                "detail_zh": "点击“展示演化过程”，再对照 QQ 消息与 Outbox 回执。",
                "detail_en": "Click Show evolution, then compare QQ messages and Outbox receipts.",
            },
        ],
    }


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    dataset = build_dataset()
    payload = json.dumps(dataset, ensure_ascii=False, indent=2)
    OUTPUT.write_text(payload + "\n", encoding="utf-8")

    template = OUTPUT.parent / "viewer.template.html"
    viewer = OUTPUT.parent / "index.html"
    embedded = json.dumps(dataset, ensure_ascii=False, separators=(",", ":"))
    viewer.write_text(
        template.read_text(encoding="utf-8").replace("__DEMO_DATA__", embedded),
        encoding="utf-8",
    )
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({len(payload)} bytes)")
    print(f"wrote {viewer.relative_to(ROOT)} ({viewer.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
