from app.workflows.dag import StepDefinition


def plan_for(task_type: str) -> list[StepDefinition]:
    if task_type == "research":
        return [
            StepDefinition("planner", "Planner"),
            StepDefinition("retriever", "Retriever", ("planner",)),
            StepDefinition("researcher", "Researcher", ("retriever",)),
            StepDefinition("critic", "Critic", ("researcher",)),
            StepDefinition(
                "synthesizer",
                "Synthesizer",
                ("researcher", "critic"),
            ),
        ]
    common = [
        StepDefinition("planner", "Planner"),
        StepDefinition("retriever", "Retriever", ("planner",)),
        StepDefinition("divergent", "DivergentThinker", ("retriever",)),
        StepDefinition("critic", "Critic", ("retriever",)),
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
                ("fusion", "critic"),
            )
        )
        return common
    common.append(
        StepDefinition(
            "synthesizer",
            "Synthesizer",
            ("divergent", "critic"),
        )
    )
    return common
