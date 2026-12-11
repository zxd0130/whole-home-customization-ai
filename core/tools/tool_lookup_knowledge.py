from core.models import RetrievedDoc
from core.rag import retrieve


def tool_lookup_knowledge(query: str, doc_ids: tuple[str, ...] | None = None) -> list[RetrievedDoc]:
    return retrieve(query, doc_ids)
