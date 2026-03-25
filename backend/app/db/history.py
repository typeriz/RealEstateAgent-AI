import json
from datetime import datetime
from typing import Dict, Any, Optional
from pathlib import Path

# Create history directory if it doesn't exist
HISTORY_DIR = Path("history")
HISTORY_DIR.mkdir(exist_ok=True)

def save_generation_history(kind: str, input_data: Dict[str, Any], output_data: Dict[str, Any]) -> None:
    """
    Save generation history to a JSON file.
    
    Args:
        kind: Type of generation ('listing', 'lead', 'investment')
        input_data: The input parameters used for generation
        output_data: The generated output
    """
    # Create filename with timestamp
    timestamp = datetime.now().isoformat()
    safe_timestamp = timestamp.replace(":", "-")
    filename = f"{kind}_{safe_timestamp}.json"
    
    # Full file path
    file_path = HISTORY_DIR / filename
    
    # Prepare data to save
    history_entry = {
        "kind": kind,
        "input": input_data,
        "output": output_data,
        "created_at": timestamp
    }
    
    # Write to file
    with open(file_path, 'w') as f:
        json.dump(history_entry, f, indent=2)

def get_generation_history(kind: Optional[str] = None, limit: int = 50, search: Optional[str] = None) -> list[Dict[str, Any]]:
    """
    Retrieve generation history from JSON files.
    
    Args:
        kind: Filter by generation type ('listing', 'lead', 'investment')
        limit: Maximum number of entries to return
        search: Optional case-insensitive text filter across kind, input, and output payloads
        
    Returns:
        List of history entries
    """
    entries = []
    normalized_search = (search or "").strip().lower()
    
    # Get all history files
    for file_path in HISTORY_DIR.glob("*.json"):
        try:
            with open(file_path, 'r') as f:
                entry = json.load(f)
                if kind is not None and entry.get('kind') != kind:
                    continue
                if normalized_search and normalized_search not in _entry_search_blob(entry):
                    continue
                if kind is None or entry.get('kind') == kind:
                    entries.append(entry)
        except Exception as e:
            print(f"Error reading history file {file_path}: {e}")
    
    # Sort by timestamp (newest first)
    entries.sort(key=lambda x: x['created_at'], reverse=True)
    
    return entries[:limit]

def get_recent_history(limit: int = 10, kind: Optional[str] = None, search: Optional[str] = None) -> list[Dict[str, Any]]:
    """
    Get recent history across all types.
    
    Args:
        limit: Maximum number of entries to return
        kind: Optional generation type filter
        search: Optional case-insensitive text filter
        
    Returns:
        List of recent history entries
    """
    return get_generation_history(kind=kind, limit=limit, search=search)


def _entry_search_blob(entry: Dict[str, Any]) -> str:
    return json.dumps(
        {
            "kind": entry.get("kind"),
            "input": entry.get("input"),
            "output": entry.get("output"),
            "created_at": entry.get("created_at"),
        },
        sort_keys=True,
        default=str,
    ).lower()
