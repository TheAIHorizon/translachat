-- TranslaChat v0: no schema yet. Persistence arrives in v1.
-- This file seeds pgvector so it's ready for v1 (messages) and v4 (embeddings).

CREATE EXTENSION IF NOT EXISTS vector;
