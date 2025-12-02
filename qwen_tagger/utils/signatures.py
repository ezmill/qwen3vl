"""Content signature generation for change detection."""

import hashlib
import json
from typing import Any


def create_content_signature(item: dict[str, Any]) -> str:
    """Create a content signature for change detection.

    Uses significant fields that indicate actual content changes,
    not just metadata updates from Eagle.

    Args:
        item: Eagle item data dictionary

    Returns:
        SHA256 hash of significant fields
    """
    significant = {
        "name": item.get("name"),
        "size": item.get("size"),
        "ext": item.get("ext"),
        "tags": sorted(item.get("tags", [])),  # Sort for consistency
        "annotation": item.get("annotation"),
        "mtime": item.get("mtime"),  # File modification time
    }

    # Create deterministic JSON string
    json_str = json.dumps(significant, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(json_str.encode()).hexdigest()


def create_folder_signature(folder: dict[str, Any], item_ids: list[str] = None) -> str:
    """Create a content signature for a folder.

    Includes item order to detect reordering.

    Args:
        folder: Eagle folder data dictionary
        item_ids: Ordered list of item IDs in the folder

    Returns:
        SHA256 hash of significant fields
    """
    significant = {
        "name": folder.get("name"),
        "tags": sorted(folder.get("tags", [])),
        "annotation": folder.get("annotation", ""),
        "item_order": item_ids or [],
    }

    json_str = json.dumps(significant, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(json_str.encode()).hexdigest()
