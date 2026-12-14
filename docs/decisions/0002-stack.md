# 0002 — Local stack for the first working loop

Date: 2026-12-12
Status: accepted

## Context

ARCHITECTURE.md leaves the framework, parser, database, vector store, and frontend open. The first milestone needs a loop that runs on this Windows machine and on the Pi without a paid API.

## Decision

- Python 3.11+ and FastAPI for the API and the static UI.
- Parser: `pypdf` and `python-docx`. Both run offline. A draft profile is suggestions until the user confirms lines. Heavier parsers (Docling, MarkItDown) stay optional later.
- Matching: 256-d hashed token embeddings and cosine similarity inside the process. No Chroma or model download in v1. The score weights are the legacy weights.
- Storage: SQLite. Profile and packet JSON is Fernet-encrypted. The key stays in `data/.key` or `JOBBOT_DATA_KEY`.
- UI: one mobile-first page of HTML, CSS, and JavaScript served by the API. No Node build.
- Ollama is optional at `http://127.0.0.1:11434`. Known paid-model hosts are refused.

## Consequences

The first loop installs with pip and does not need Docker. Embedding quality is lexical, not a neural model. Swapping in Ollama embeddings later does not change the contract.
