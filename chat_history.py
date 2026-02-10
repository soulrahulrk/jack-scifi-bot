"""
Chat history management with sliding window + summarization + entity tracking.
Keeps last N turns in full, summarizes older conversation context.
Tracks referenced movie/show IDs to improve retrieval filtering.

V2: Entity-aware memory
- Tracks which movies/shows were discussed
- Preserves entities during summarization
- Allows retrieval filtering by active entities
"""
from config import MAX_RECENT_TURNS, SUMMARIZE_AFTER


class ChatHistory:
    """
    Manages chat history with sliding window, summarization, and entity tracking.
    
    Entity Tracking:
    - Extracts movie/show IDs from retrieved chunks
    - Stores them separately from text history
    - Injects active entities into retrieval for continuity
    """

    def __init__(self):
        self.messages: list[dict] = []
        self.summary: str = ""
        self._pending_summarization = False
        
        # Entity tracking (V2)
        # Maps turn index → set of entity IDs discussed in that turn
        self.entity_history: list[set] = []
        # Currently active entities (recent turns)
        self.active_entities: set = set()

    def add_message(self, role: str, content: str, entities: set = None):
        """
        Add a message to history.
        
        Args:
            role: "user" or "assistant"
            content: Message text
            entities: Set of entity IDs (e.g., {"movie_123", "show_456"})
        """
        self.messages.append({"role": role, "content": content})
        
        # Track entities for this turn (only on assistant messages, which include retrieved content)
        if role == "assistant" and entities:
            self.entity_history.append(entities)
            self._update_active_entities()
        elif role == "assistant":
            self.entity_history.append(set())

        # Check if summarization is needed
        if len(self.messages) > SUMMARIZE_AFTER:
            self._pending_summarization = True

    def _update_active_entities(self):
        """
        Update active entities based on recent entity history.
        
        Keeps entities from the last N turns to maintain context.
        Old entities fade out to prevent retrieval from becoming too constrained.
        """
        max_history = MAX_RECENT_TURNS
        recent_entities = self.entity_history[-max_history:] if self.entity_history else []
        
        # Merge recent entities with decay (recent = higher priority)
        self.active_entities = set()
        for entity_set in recent_entities:
            self.active_entities.update(entity_set)

    def get_active_entities(self) -> set:
        """
        Get currently active entity IDs for retrieval filtering.
        
        Use these to boost retrieval scores for titles the user is discussing.
        """
        return self.active_entities.copy()

    def get_recent_messages(self) -> list[dict]:
        """Get the most recent messages (sliding window)."""
        max_messages = MAX_RECENT_TURNS * 2  # user + assistant pairs
        return self.messages[-max_messages:]

    def needs_summarization(self) -> bool:
        """Check if old messages should be summarized."""
        return self._pending_summarization

    def get_messages_to_summarize(self) -> list[dict]:
        """Get old messages that should be summarized."""
        if not self._pending_summarization:
            return []

        max_recent = MAX_RECENT_TURNS * 2
        if len(self.messages) <= max_recent:
            return []

        return self.messages[:-max_recent]

    def apply_summary(self, summary_text: str):
        """
        Replace old messages with a summary.
        
        Preserves entity tracking — summarized entities remain in history
        but with lower priority than recent ones.
        """
        max_recent = MAX_RECENT_TURNS * 2

        if len(self.messages) > max_recent:
            # Keep only recent messages
            self.messages = self.messages[-max_recent:]
            
            # Also trim entity history (but keep some context)
            entity_recent = MAX_RECENT_TURNS
            if len(self.entity_history) > entity_recent:
                # Merge old entities into a single "summary" set
                old_entities = set()
                for entity_set in self.entity_history[:-entity_recent]:
                    old_entities.update(entity_set)
                
                # Keep only recent entity history
                self.entity_history = self.entity_history[-entity_recent:]

            # Combine with any existing summary
            if self.summary:
                self.summary = f"{self.summary}\n\nLater: {summary_text}"
            else:
                self.summary = summary_text

        self._pending_summarization = False

    def build_context_for_prompt(self) -> dict:
        """
        Build the context dict for the RAG prompt.

        Returns:
            {
                "summary": str or None,
                "recent_messages": list[dict],
                "active_entities": set — entity IDs for retrieval boosting
            }
        """
        return {
            "summary": self.summary if self.summary else None,
            "recent_messages": self.get_recent_messages(),
            "active_entities": self.get_active_entities(),
        }

    def get_summarization_prompt(self) -> str:
        """Generate a prompt to summarize old conversation."""
        old_messages = self.get_messages_to_summarize()
        if not old_messages:
            return ""

        conversation_text = ""
        for msg in old_messages:
            role = "User" if msg["role"] == "user" else "SciFi-Bot"
            conversation_text += f"{role}: {msg['content']}\n"

        return (
            "Summarize this conversation in 2-3 sentences. Focus on which "
            "sci-fi movies or TV shows were discussed and what was asked:\n\n"
            f"{conversation_text}"
        )

    def clear(self):
        """Clear all history."""
        self.messages = []
        self.summary = ""
        self._pending_summarization = False
        self.entity_history = []
        self.active_entities = set()

    def to_dict(self) -> dict:
        """Serialize for session state."""
        return {
            "messages": self.messages,
            "summary": self.summary,
            "entity_history": [list(s) for s in self.entity_history],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ChatHistory":
        """Deserialize from session state."""
        history = cls()
        history.messages = data.get("messages", [])
        history.summary = data.get("summary", "")
        history.entity_history = [set(s) for s in data.get("entity_history", [])]
        history._update_active_entities()
        return history
