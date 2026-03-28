# California Real Estate Knowledge Base

This dataset is the starter California real estate knowledge base for the app's future RAG layer.

## Files

- `ca_real_estate_knowledge_base.json`: 500 structured knowledge entries
- `../../scripts/generate_ca_real_estate_kb.py`: source generator for rebuilding the dataset
- `../../scripts/validate_ca_real_estate_kb.py`: lightweight validation helper

## Schema

Each entry uses this shape:

```json
{
  "id": "ca_re_0001",
  "topic": "Agency",
  "subtopic": "Fiduciary Duty",
  "question": "What is fiduciary duty in California real estate?",
  "answer": "Concise knowledge answer.",
  "practical_note": "Short real-world usage note.",
  "tags": ["agency", "fiduciary", "dre", "exam"],
  "source": "starter_kb_internal"
}
```

## Intent

The dataset is designed for:

- exam-style question answering
- practical agent workflow assistance
- future embedding and retrieval
- client-friendly explanation generation

It is written as educational knowledge content, not legal advice.

## Rebuild and Validate

From the repo root:

```bash
python scripts/generate_ca_real_estate_kb.py
python scripts/validate_ca_real_estate_kb.py
```
