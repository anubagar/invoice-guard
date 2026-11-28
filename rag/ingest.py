"""Day 5: load the policy rules into a Chroma vector database.

Usage (from inside the rag/ folder, venv active):
    python ingest.py
Creates ../chroma_db (ignored by Git). Re-running rebuilds it from scratch.
The first run downloads a small embedding model (about 90 MB), so it needs internet.
Needs:  pip install langchain-chroma langchain-huggingface chromadb sentence-transformers
"""
import re
import shutil
from pathlib import Path

from check_rules import load_chunks

EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
COLLECTION = "policy_rules"
PERSIST_DIR = Path(__file__).resolve().parent.parent / "chroma_db"


def chunk_to_record(c):
    codes = re.search(r"Reason codes:\s*(.+)", c["body"]).group(1)
    action = re.search(r"Action:\s*(\w+)", c["body"]).group(1)
    text = f"{c['rule_id']} {c['title']} ({c['doc']})\n{c['body']}"
    meta = {"rule_id": c["rule_id"], "title": c["title"], "doc": c["doc"], "action": action,
            "reason_codes": ",".join(x.strip() for x in codes.split(","))}
    return text, meta


def get_embeddings():
    try:
        from langchain_huggingface import HuggingFaceEmbeddings
    except ImportError:
        from langchain_community.embeddings import HuggingFaceEmbeddings
    return HuggingFaceEmbeddings(model_name=EMBED_MODEL)


def main():
    from langchain_chroma import Chroma

    records = [chunk_to_record(c) for c in load_chunks()]
    if PERSIST_DIR.exists():
        shutil.rmtree(PERSIST_DIR)
    Chroma.from_texts(
        texts=[t for t, _ in records], metadatas=[m for _, m in records],
        ids=[m["rule_id"] for _, m in records], embedding=get_embeddings(),
        collection_name=COLLECTION, persist_directory=str(PERSIST_DIR))
    print(f"Stored {len(records)} rules in {PERSIST_DIR}")


if __name__ == "__main__":
    main()
