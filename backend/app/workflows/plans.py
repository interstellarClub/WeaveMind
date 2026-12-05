from app.workflows.dag import StepDefinition


def plan_for(task_type: str) -> list[StepDefinition]:
    if task_type == "research":
        return [
            StepDefinition("planner", "Planner"),
            StepDefinition("retriever", "Retriever", ("planner",)),
            StepDefinition("topics", "TopicInducer", ("retriever",)),
            StepDefinition(
                "researcher",
                "Researcher",
                ("retriever", "topics"),
            ),
            StepDefinition("critic", "Critic", ("researcher",)),
            StepDefinition(
                "novelty",
                "NoveltyReviewer",
                ("researcher",),
            ),
            StepDefinition(
                "growth_critic",
                "GrowthCritic",
                ("researcher", "novelty"),
            ),
            StepDefinition(
                "feasibility",
                "FeasibilityReviewer",
                ("researcher",),
            ),
            StepDefinition(
                "citation_verifier",
                "CitationVerifier",
                ("researcher",),
            ),
            StepDefinition(
                "synthesizer",
                "Synthesizer",
                (
                    "researcher",
                    "critic",
                    "novelty",
                    "growth_critic",
                    "feasibility",
                    "citation_verifier",
                ),
            ),
        ]
    common = [
        StepDefinition("planner", "Planner"),
        StepDefinition("retriever", "Retriever", ("planner",)),
        StepDefinition("topics", "TopicInducer", ("retriever",)),
        StepDefinition("divergent", "DivergentThinker", ("retriever",)),
        StepDefinition("critic", "Critic", ("retriever",)),
        StepDefinition("novelty", "NoveltyReviewer", ("divergent",)),
        StepDefinition("growth_critic", "GrowthCritic", ("divergent", "novelty")),
        StepDefinition("feasibility", "FeasibilityReviewer", ("divergent",)),
        StepDefinition("citation_verifier", "CitationVerifier", ("retriever",)),
    ]
    if task_type == "fusion":
        common.append(
            StepDefinition(
                "fusion",
                "FusionDesigner",
                ("divergent", "critic"),
            )
        )
        common.append(
            StepDefinition(
                "synthesizer",
                "Synthesizer",
                (
                    "fusion",
                    "critic",
                    "novelty",
                    "growth_critic",
                    "feasibility",
                    "citation_verifier",
                ),
            )
        )
        return common
    common.append(
        StepDefinition(
            "synthesizer",
            "Synthesizer",
            (
                "divergent",
                "critic",
                "novelty",
                "growth_critic",
                "feasibility",
                "citation_verifier",
            ),
        )
    )
    return common
