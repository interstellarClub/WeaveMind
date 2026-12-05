from app.workflows.plans import plan_for


def test_research_plan_uses_researcher_and_synthesis() -> None:
    steps = plan_for("research")
    assert [step.role for step in steps] == [
        "Planner",
        "Retriever",
        "TopicInducer",
        "Researcher",
        "Critic",
        "NoveltyReviewer",
        "GrowthCritic",
        "FeasibilityReviewer",
        "CitationVerifier",
        "Synthesizer",
    ]
