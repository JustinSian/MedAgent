"""Bounded retrieval over a single verified product. No cross-product nearest neighbours."""

import math
import re
import time
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from threading import Lock

import numpy as np

from . import local_ai
from .review import event

# Query-side vocabulary only. Never change a quotation or the label itself.
ALIASES = (
    ("保存|保管|存放|储存|放置|温度|冷藏|避光|光照|光线|密封|防潮|湿度", "贮藏"),
    ("副反应|副作用|身体不适", "不良反应"),
    ("成分|配方|辅料", "成份"),
    ("牌子|英文名|商品名|通用名", "药品名称"),
    ("厂家|制造商", "生产企业"),
    ("搭配|联合使用|一起服|同服|联用", "药物相互作用"),
    ("小孩|孩子", "儿童"),
    ("老人", "老年"),
    ("孕期", "妊娠"),
    ("发烧", "发热"),
    ("牙疼", "牙痛"),
    ("头疼", "头痛"),
)
NOISE = re.compile(
    r"说明书|处方|第[一二三四五六七八1-8](?:种药?|行)|这个药|本品|药品的|哪一段|哪部分|哪段|"
    r"描述|文字|什么|相关|有没有|哪里|哪些|查找|情况|记录|内容|出现|怎么|是否|一下|要求|"
    r"检索|查询|查证|帮我|关于|查查|提示|写到|提到|请问|讲到|一段|看看|找找|有关的|查阅|使用的"
)
_cache_lock = Lock()


def tokens(text):
    parts = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.lower())
    words = []
    for p in parts:
        if p.isascii():
            if len(p) >= 2:
                words.append(p)
        else:
            for n in (2, 3):
                words.extend(p[i : i + n] for i in range(len(p) - n + 1))
    return words


def bm25(query, corpus):
    """BM25, k1=1.2, b=0.75. IDF is positive even with a small scoped corpus."""
    counts = [Counter(tokens(p)) for p in corpus]
    avg = sum(c.total() for c in counts) / max(1, len(counts)) or 1
    scores = np.zeros(len(counts))
    for term in sorted(set(tokens(query))):
        df = sum(term in c for c in counts)
        idf = math.log1p((len(counts) - df + 0.5) / (df + 0.5))
        for i, c in enumerate(counts):
            freq = c[term]
            if freq:
                scores[i] += idf * freq * 2.2 / (freq + 1.2 * (0.25 + 0.75 * c.total() / avg))
    return scores


def encode(inputs):
    data = local_ai.request("embed", dict(input=inputs))
    matrix = np.asarray(data["embeddings"], dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[0] != len(inputs) or not 8 <= matrix.shape[1] <= 8192:
        raise ValueError("invalid embeddings")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms <= 0).any():
        raise ValueError("bad embedding norm")
    processed = data.get("prompt_eval_count")
    return matrix / norms, processed if type(processed) is int and 0 <= processed <= 10**8 else None


@lru_cache(maxsize=96)
def cached_documents(model, corpus):
    # Key includes the configured model and all text. User queries are never cached.
    return encode(["search_document: " + v for v in corpus])


def top(scores, k=8):
    return [int(i) for i in np.argsort(-scores, kind="stable") if scores[i] > 0][:k]


def best_sentence(text, query):
    choices = re.findall(r"[^。！？]+[。！？]?", text)

    def overlap(line):
        return len(set(tokens(line)) & set(tokens(query)))

    line = max(choices, key=overlap, default=text).strip()
    match = SequenceMatcher(None, query.lower(), line.lower(), autojunk=False).find_longest_match()
    word = line[match.b : match.b + match.size] if match.size >= 2 else ""
    return line, word


def search(question, document, *, dense=True):
    """Only server-selected, non-empty, unclipped source material enters this function."""
    from .reader import usable

    start = time.perf_counter()
    hits = [h for h in document if not h["gap"] and usable(h)]
    info = dict(engine="bm25", candidates=0, embedding_tokens=0, model="", degraded="", ranked=[])
    if not hits:
        return [], info, [event(start, "bm25", "无可检索的有效摘录", "partial")]
    if len({h["drug_id"] for h in hits}) != 1:
        raise ValueError("one product per retrieval")
    raw = NOISE.sub(" ", question).strip()
    expanded = raw + " " + " ".join(alias for pat, alias in ALIASES if re.search(pat, raw))
    corpus = tuple(h["section"] + " " + usable(h) for h in hits)
    scores = bm25(raw, corpus)
    lex = top(scores)
    info["lexical_ids"] = [hits[i]["id"] for i in lex[:3]]
    trace = [event(start, "bm25", f"范围 {len(hits)} 节 · 原词召回 {len(lex)} 节")]
    sem = []
    cos = np.zeros(len(hits))
    model = local_ai.model("embed") if dense else ""
    if model:
        t = time.perf_counter()
        info.update(model=model, embedding_tokens=None)
        try:
            if not _cache_lock.acquire(timeout=1.5):
                raise local_ai.Unavailable("busy")
            try:
                before = cached_documents.cache_info().hits
                docs, dt = cached_documents(model, corpus)
                cached = cached_documents.cache_info().hits > before
            finally:
                _cache_lock.release()
            query, qt = encode(["search_query: " + question])
            cos = docs @ query[0]
            sem = top(cos)
            info.update(
                engine="hybrid",
                cache_hit=cached,
                embedding_tokens=(qt + (0 if cached else dt))
                if qt is not None and (cached or dt is not None)
                else None,
            )
            trace.append(
                event(
                    t,
                    "vector",
                    f"{docs.shape[1]} 维 · 召回 {len(sem)} 节 · "
                    + ("复用文档向量" if cached else "构建文档向量"),
                )
            )
        except (local_ai.Unavailable, ValueError, KeyError, TypeError, OverflowError) as exc:
            info["degraded"] = (
                str(exc) if isinstance(exc, local_ai.Unavailable) else "invalid_vector"
            )
            trace.append(event(t, "vector", "向量服务不可用，使用关键词检索", "error"))
    t = time.perf_counter()
    # Include expanded terms in the lexical pool. Retain unexpanded BM25 for ablation.
    extended = bm25(expanded, corpus)
    terms = set(tokens(expanded))
    lexical = top(extended)
    fused = Counter()
    for ranking in (lexical, sem):
        for rank, i in enumerate(ranking, 1):
            fused[i] += 1 / (20 + rank)
    info["candidates"] = len(fused)
    trace.append(event(t, "fusion", f"按名次融合并去重 · {len(fused)} 个候选章节"))
    t = time.perf_counter()
    ranked = []
    for i, rrf in fused.items():
        h = hits[i]
        line, word = best_sentence(usable(h), expanded)
        matches = terms & set(tokens(corpus[i]))
        title = h["section"] in expanded
        # Dense similarity can improve rank, but cannot justify a quotation alone.
        if not matches:
            continue
        coverage = len(matches) / max(1, len(terms))
        exact = bool(raw and len(raw) > 1 and raw in corpus[i])
        if not title and not exact and len(matches) < 2 and coverage < 0.10:
            continue
        score = (
            0.30 * extended[i] / max(1e-9, max(extended))
            + 0.22 * coverage
            + 0.18 * min(rrf * 10.5, 1)
            + 0.10 * max(0, cos[i])
            + 0.20 * title
            + 0.10 * exact
        )
        ranked.append((float(score), i, line, word))
    ranked.sort(key=lambda x: (-x[0], x[1]))
    refs = []
    for score, i, line, word in ranked[:3]:
        if score < ranked[0][0] * 0.48 or not line:
            continue
        h = hits[i]
        refs.append(
            dict(
                id=h["id"],
                section=h["section"],
                kind="ranked",
                quote=line,
                term=word,
                partial=line != h["text"],
            )
        )
        info["ranked"].append(
            dict(
                id=h["id"],
                bm25=round(float(extended[i]), 3),
                cosine=round(float(cos[i]), 4) if sem else None,
                score=round(score, 4),
            )
        )
    trace.append(
        event(
            t,
            "rerank",
            f"按词项覆盖、标题和排序分重排 · 保留 {len(refs)} 节",
            "ok" if refs else "partial",
        )
    )
    return refs, info, trace
