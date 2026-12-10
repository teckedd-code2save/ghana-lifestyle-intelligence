from lifestyle_intelligence.researcher.tools import Finding

class DemoResearchTool:
    """Deterministic fixture for exercising the workflow without paid API calls."""
    name = "demo"

    def research(self, goal_title: str, description: str, scope: dict) -> list[Finding]:
        area = scope.get("area", "Ghana")
        return [Finding(
            subject=f"Research plan: {goal_title}",
            finding_type="research_plan",
            content=f"Scope: {area}. Workflow fixture only, not a factual business listing. "
                    "Connect a discovery provider to collect real sources.",
            source_url=None,
            confidence=0.0,
        )]
