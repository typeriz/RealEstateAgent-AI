from pydantic import BaseModel
from typing import Dict, Any, List, Optional


class GenerationHistoryEntry(BaseModel):
    kind: str
    input: Dict[str, Any]
    output: Dict[str, Any]
    created_at: str

class GenerationHistoryResponse(BaseModel):
    entries: List[GenerationHistoryEntry]