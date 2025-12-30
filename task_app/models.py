from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional


TaskStatus = Literal["pending", "in_progress", "completed", "cancelled"]


@dataclass
class Task:
    id: str
    title: str
    status: TaskStatus = "pending"
    details_md: str = ""
    depends_on: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)


@dataclass
class Plan:
    meta: Dict[str, str] = field(default_factory=dict)
    context_md: str = ""
    opportunity_output_schema_md: str = ""
    option_chain_schema_md: str = ""
    overview_schema_md: str = ""
    strategy_types: List[str] = field(default_factory=list)
    tasks: List[Task] = field(default_factory=list)

    def get_task(self, task_id: str) -> Optional[Task]:
        for t in self.tasks:
            if t.id == task_id:
                return t
        return None


