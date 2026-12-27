"""In-memory isolated conversation history manager."""

import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class ConversationService:
    """Manages isolated chat conversations and message histories."""

    MAX_CONVERSATIONS = 200
    MAX_MESSAGES_PER_CONVERSATION = 100

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._conversations: Dict[str, Dict[str, Any]] = {}

    def create_conversation(
        self,
        title: Optional[str] = None,
        source_id: Optional[str] = None,
        water_use_category: str = "drinking_water",
    ) -> Dict[str, Any]:
        cid = f"CONV-{uuid.uuid4().hex[:10].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        conv = {
            "conversation_id": cid,
            "title": title or (f"Source {source_id}" if source_id else "General Purification Chat"),
            "source_id": source_id,
            "water_use_category": water_use_category,
            "created_at": now,
            "updated_at": now,
            "messages": [],
        }
        with self._lock:
            while len(self._conversations) >= self.MAX_CONVERSATIONS:
                oldest_id = next(iter(self._conversations))
                self._conversations.pop(oldest_id, None)
            self._conversations[cid] = conv
        return conv

    def append_turn(
        self,
        conversation_id: str,
        user_message: str,
        assistant_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        with self._lock:
            conv = self._conversations.get(conversation_id)
            if conv is None:
                raise KeyError(f"Conversation '{conversation_id}' not found.")
            now = datetime.now(timezone.utc).isoformat()
            conv["messages"].append({"role": "user", "content": user_message, "timestamp": now})
            conv["messages"].append({"role": "assistant", **assistant_payload, "timestamp": now})
            if len(conv["messages"]) > self.MAX_MESSAGES_PER_CONVERSATION:
                conv["messages"] = conv["messages"][-self.MAX_MESSAGES_PER_CONVERSATION :]
            if assistant_payload.get("resolved_source_id"):
                conv["last_resolved_source_id"] = assistant_payload["resolved_source_id"]
            conv["updated_at"] = now
            return conv

    def list_conversations(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [
                {
                    "conversation_id": c["conversation_id"],
                    "title": c["title"],
                    "source_id": c["source_id"],
                    "water_use_category": c["water_use_category"],
                    "message_count": len(c["messages"]),
                    "updated_at": c["updated_at"],
                }
                for c in reversed(list(self._conversations.values()))
            ]

    def get_conversation(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._conversations.get(conversation_id)

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._lock:
            return self._conversations.pop(conversation_id, None) is not None
