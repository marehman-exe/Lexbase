import re

from models.orm import ResearchMessage

_FOLLOW_UP_PREFIX = re.compile(
    r"^(?:and\b|also\b|what about\b|how about\b|what if\b|why\b|how so\b|"
    r"does (?:it|that|this)\b|did (?:it|that|this)\b|is (?:it|that|this)\b|"
    r"can (?:it|that|this)\b|which one\b|what does that\b)",
    re.IGNORECASE,
)


def standalone_search_query(
    message: str,
    recent_messages: list[ResearchMessage],
    max_length: int = 500,
) -> str:
    """Add only prior user-question context when a turn depends on earlier turns."""
    query = message.strip()
    words = query.split()
    if len(words) > 6 and not _FOLLOW_UP_PREFIX.search(query):
        return query[:max_length]

    prior_questions = [
        item.content.strip()
        for item in recent_messages
        if item.role == "user" and item.content and item.content.strip() != query
    ][-3:]
    if not prior_questions:
        return query[:max_length]

    context = " ".join(prior_questions)
    prefix = f"Prior research questions: {context}. Follow-up: "
    available = max_length - len(prefix)
    if available <= 0:
        return query[-max_length:]
    return f"{prefix}{query[-available:]}".strip()
