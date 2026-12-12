from dataclasses import dataclass, field
from typing import Protocol

@dataclass
class Finding:
    subject: str
    finding_type: str
    content: str
    source_url: str | None
    confidence: float
    attributes: dict = field(default_factory=dict)

class ResearchTool(Protocol):
    name: str
    def research(self, goal_title: str, description: str, scope: dict) -> list[Finding]:
        """Return findings with evidence; implementations must not invent sources."""
