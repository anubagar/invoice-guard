"""Find the policy rules that matter for the reason codes an invoice triggered.

    from retriever import PolicyRetriever
    r = PolicyRetriever()                                   # Chroma if available, else keyword fallback
    hits = r.for_reason_codes(['duplicate_invoice'], preferred_action='reject')
    print(hits[0]['rule_id'], hits[0]['title'])

Ranking = (1) rules TAGGED with the fired reason codes (specific rules beat broad ones such as the
audit rule that lists every code), (2) a bonus when the rule's action matches the decision,
(3) meaning similarity to the query (embeddings in Chroma, word overlap in the fallback).
"""
import math
import re
from collections import Counter
from pathlib import Path

from check_rules import load_chunks

PERSIST_DIR = Path(__file__).resolve().parent.parent / "chroma_db"
COLLECTION = "policy_rules"
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

CODE_QUERIES = {
    "clean": "when approval is allowed because every check passes",
    "over_limit": "invoice total above the vendor approval limit",
    "duplicate_invoice": "invoice number already paid, duplicate invoice",
    "unknown_vendor": "vendor not in the vendor master list",
    "invalid_iban": "IBAN fails length or checksum validation",
    "iban_mismatch": "IBAN on invoice differs from the vendor record, bank account change",
    "tamper_suspected": "tamper score above threshold, altered amount, pasted patch, moved stamp",
    "future_date": "invoice dated after the processing date",
    "extraction_mismatch": "extracted value not found in the document text",
    "suspicious_text": "text in the document giving instructions to the system or reviewer",
    "processing_error": "document could not be read or a tool failed",
}
STOP = set("a an the of to in on for is are be it as at by or and if not no any that this with from "
           "must may should never only than into its their they them can has have".split())


def _tokens(text):
    return [w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP and len(w) > 2]


class _KeywordIndex:
    """Dependency-free fallback: cosine similarity over word counts."""

    def __init__(self, records):
        self.records = records
        self.vecs = [Counter(_tokens(r["text"])) for r in records]

    def scores(self, query):
        q = Counter(_tokens(query))
        qn = math.sqrt(sum(v * v for v in q.values())) or 1.0
        out = []
        for v in self.vecs:
            dot = sum(q[w] * v[w] for w in q)
            out.append(dot / (qn * (math.sqrt(sum(x * x for x in v.values())) or 1.0)))
        return out


class _ChromaIndex:
    def __init__(self, records):
        try:
            from langchain_huggingface import HuggingFaceEmbeddings
        except ImportError:
            from langchain_community.embeddings import HuggingFaceEmbeddings
        from langchain_chroma import Chroma
        self.records = records
        self.store = Chroma(collection_name=COLLECTION, persist_directory=str(PERSIST_DIR),
                            embedding_function=HuggingFaceEmbeddings(model_name=EMBED_MODEL))

    def scores(self, query):
        found = self.store.similarity_search_with_score(query, k=len(self.records))
        by_id = {doc.metadata["rule_id"]: 1.0 / (1.0 + dist) for doc, dist in found}   # distance -> similarity
        return [by_id.get(r["rule_id"], 0.0) for r in self.records]


class PolicyRetriever:
    def __init__(self, backend="auto"):
        self.records = []
        for c in load_chunks():
            codes = re.search(r"Reason codes:\s*(.+)", c["body"]).group(1)
            self.records.append({
                "rule_id": c["rule_id"], "title": c["title"], "doc": c["doc"],
                "action": re.search(r"Action:\s*(\w+)", c["body"]).group(1),
                "reason_codes": [x.strip() for x in codes.split(",")],
                "text": f"{c['rule_id']} {c['title']} ({c['doc']})\n{c['body']}", "body": c["body"]})
        self.backend = "keyword"
        self.index = None
        if backend in ("auto", "chroma"):
            try:
                if not PERSIST_DIR.exists():
                    raise FileNotFoundError("run ingest.py first")
                self.index, self.backend = _ChromaIndex(self.records), "chroma"
            except Exception as e:
                if backend == "chroma":
                    raise
                print(f"[retriever] Chroma not available ({type(e).__name__}: {e}); using keyword fallback")
        if self.index is None:
            self.index = _KeywordIndex(self.records)

    def search(self, query, reason_codes=(), preferred_action=None, k=3):
        sims = self.index.scores(query)
        ranked = []
        for rec, sim in zip(self.records, sims):
            tag = sum(1.0 / len(rec["reason_codes"]) for c in reason_codes if c in rec["reason_codes"])
            bonus = 0.5 if preferred_action and rec["action"] == preferred_action else 0.0
            ranked.append((tag + bonus + 0.5 * sim, rec))
        ranked.sort(key=lambda x: -x[0])
        return [{**{k_: v for k_, v in rec.items() if k_ != "text"}, "score": round(s, 3)}
                for s, rec in ranked[:k]]

    def for_reason_codes(self, codes, preferred_action=None, k=3):
        codes = list(codes) or ["clean"]
        query = ". ".join(CODE_QUERIES.get(c, c) for c in codes)
        return self.search(query, codes, preferred_action, k)


def format_citation(hit):
    return f"{hit['rule_id']} ({hit['doc'].split(': ', 1)[-1]})"
