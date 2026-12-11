import math
import re
from collections import Counter
from functools import lru_cache
from typing import NamedTuple

import jieba

from core.mock_data import KNOWLEDGE_BASE, KnowledgeChapter
from core.models import RetrievedDoc

# 生产替换为 Qwen3-Embedding + Milvus + RRF + cross-encoder。
try:
    from rank_bm25 import BM25Okapi
except ImportError:
    class BM25Okapi:
        """Offline equivalent of the scoring used by rank_bm25.BM25Okapi."""

        def __init__(self, corpus: list[list[str]]) -> None:
            self.frequencies = [Counter(tokens) for tokens in corpus]
            self.lengths = [len(tokens) for tokens in corpus]
            self.average_length = sum(self.lengths) / len(corpus)
            occurrences = Counter(token for document in self.frequencies for token in document)
            inverse = {token: math.log(len(corpus) - count + 0.5) - math.log(count + 0.5)
                       for token, count in occurrences.items()}
            floor = 0.25 * sum(inverse.values()) / len(inverse)
            self.idf = {token: value if value >= 0 else floor for token, value in inverse.items()}

        def get_scores(self, query: list[str]) -> list[float]:
            scores = []
            for frequencies, length in zip(self.frequencies, self.lengths):
                normalizer = 1.5 * (0.25 + 0.75 * length / self.average_length)
                score = sum(self.idf.get(token, 0.0) * (frequencies[token] * 2.5)
                            / (frequencies[token] + normalizer) for token in query)
                scores.append(score)
            return scores


_STOP = {"和", "与", "的", "了", "吗", "呢", "怎么", "什么", "以及", "给", "我", "请", "帮", "帮我", "有", "做"}
_WORD = re.compile(r"[a-z0-9\u4e00-\u9fff]", re.I)


@lru_cache(maxsize=256)
def tokenize(text: str) -> tuple[str, ...]:
    return tuple(token for token in jieba.cut_for_search(text.lower())
                 if _WORD.search(token) and token not in _STOP)


class KnowledgeChild(NamedTuple):
    parent: KnowledgeChapter
    paragraph: str
    terms: set[str]


@lru_cache(maxsize=1)
def _knowledge_index() -> tuple[list[KnowledgeChild], BM25Okapi]:
    children = []
    corpus = []
    for chapter in KNOWLEDGE_BASE:
        for paragraph in chapter["paragraphs"]:
            words = list(tokenize(paragraph))
            children.append(KnowledgeChild(chapter, paragraph, set(words)))
            corpus.append(words)
    return children, BM25Okapi(corpus)


def retrieve(query: str, doc_ids: tuple[str, ...] | None = None) -> list[RetrievedDoc]:
    query_tokens = list(tokenize(query))
    query_terms = set(query_tokens)
    if not query_terms:
        return []
    children, index = _knowledge_index()
    scores = index.get_scores(query_tokens)
    eligible = [offset for offset, child in enumerate(children)
                if child.terms & query_terms and (doc_ids is None or child.parent["doc_id"] in doc_ids)]
    best = sorted(eligible, key=lambda offset: (-scores[offset], offset))[:10]
    coverage = {offset: len(children[offset].terms & query_terms) / len(query_terms) for offset in best}
    ranked = sorted(best, key=lambda offset: (-coverage[offset], -scores[offset], offset))

    results: list[RetrievedDoc] = []
    seen: set[str] = set()
    for offset in ranked:
        chapter = children[offset].parent
        if chapter["doc_id"] in seen:
            continue
        seen.add(chapter["doc_id"])
        results.append(RetrievedDoc(
            doc_id=chapter["doc_id"], title=chapter["title"],
            parent_text="\n\n".join((chapter["title"], chapter["overview"], *chapter["paragraphs"])),
            matching_paragraph=children[offset].paragraph, bm25_score=round(float(scores[offset]), 3),
            keyword_coverage=round(coverage[offset], 3),
        ))
        if len(results) == 3:
            break
    return results
