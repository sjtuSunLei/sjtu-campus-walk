import os
from pathlib import Path

from .store import DEFAULT_DB, KnowledgeStore


def runtime_store():
    return KnowledgeStore(Path(os.getenv('KNOWLEDGE_DB') or DEFAULT_DB), readonly=True)
