"""Conversation context management."""

import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ConversationContext:
    session_id: str
    customer_id: Optional[str] = None
    order_id: Optional[str] = None
    previous_actions: list = field(default_factory=list)
    conversation_history: list = field(default_factory=list)
    clarification_attempts: int = 0
    tool_failures: int = 0
    escalated: bool = False
    resolved: bool = False
    start_time: float = field(default_factory=time.time)

    # --- mutation helpers ---

    def add_action(self, action: str) -> None:
        self.previous_actions.append({"action": action, "timestamp": time.time()})

    def add_message(self, role: str, content) -> None:
        self.conversation_history.append({"role": role, "content": content})

    def get_messages(self) -> list:
        return list(self.conversation_history)

    # --- read helpers ---

    def duration(self) -> float:
        return time.time() - self.start_time

    def summary(self) -> str:
        return (
            f"session={self.session_id} | "
            f"customer={self.customer_id or 'unknown'} | "
            f"order={self.order_id or 'unknown'} | "
            f"actions={len(self.previous_actions)} | "
            f"turns={sum(1 for m in self.conversation_history if m['role'] == 'user')} | "
            f"duration={self.duration():.1f}s | "
            f"resolved={self.resolved} | "
            f"escalated={self.escalated}"
        )
