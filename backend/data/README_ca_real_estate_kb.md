# California Real Estate Knowledge Base

This dataset is the compiled California real estate knowledge base used by the app before any web fallback.

## Files

- `ca_real_estate_knowledge_base.json`: compiled runtime knowledge-base artifact loaded by the backend service
- `ca_real_estate_kb/sources.json`: authoritative source registry used during generation
- `ca_real_estate_kb/records/*.json`: authored knowledge records grouped by compliance, workflow, client education, and scenarios
- `../../scripts/generate_ca_real_estate_kb.py`: generator that compiles authored records into the runtime JSON
- `../../scripts/validate_ca_real_estate_kb.py`: validation helper for schema, topic breadth, and layer coverage

## Runtime Contract

Every compiled entry preserves the legacy fields consumed by the existing app:

```json
{
  "id": "ca_re_0001",
  "topic": "Agency",
  "subtopic": "Fiduciary Duty",
  "question": "What is fiduciary duty in California real estate?",
  "answer": "Concise knowledge answer.",
  "practical_note": "Short real-world usage note.",
  "tags": ["fiduciary", "agency", "ethics"],
  "source": "starter_kb_internal"
}
```

The compiled artifact also carries richer retrieval metadata, including:

- `title`
- `category`
- `layer`
- `jurisdiction`
- `source_type`
- `authority_level`
- `summary`
- `body`
- `citation_label`
- `effective_date`
- `source_url`
- `trust_score`
- `related_topics`
- `qa_pairs`
- `examples`
- `prohibited_advice_flags`
- `aliases`
- `escalation_targets`

## Authoring Model

The authored records are meant to be retrieval-sized chunks rather than giant topic blobs. Prefer one record per practical concept or scenario, such as:

- one compliance rule
- one workflow explainer
- one client-facing FAQ
- one scenario guardrail

The `layer` field is used to distinguish:

- `law`
- `ethics`
- `workflow`
- `faq`
- `scenario`
- `compliance_risk`
- `client_education`

## Rebuild and Validate

From the repo root:

```bash
python scripts/generate_ca_real_estate_kb.py
python scripts/validate_ca_real_estate_kb.py
```

The knowledge base is educational and practice-support content for California real estate agents. It is not a substitute for broker, attorney, lender, escrow, title, tax, or other specialist advice.
