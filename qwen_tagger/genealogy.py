"""Genealogy builder for extracting and storing image relationships.

Parses ComfyUI metadata from Eagle items and builds a graph of
parent-child relationships based on source images used in generation.
"""

import hashlib
import json
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
from PIL import Image

from .genealogy_db import GenealogyDatabase, ImageNode, get_genealogy_database
from .eagle_client import EagleClient, EagleItem
from .comfy_metadata import extract_comfy_metadata
from .logging_config import get_logger


logger = get_logger(__name__)


@dataclass
class GenealogyResult:
    """Result of processing an image for genealogy."""
    image_id: int  # Database ID of the processed image
    filename: str
    source_count: int  # Number of source images found
    sources_resolved: int  # Number successfully matched
    sources_unresolved: list[str] = field(default_factory=list)  # Filenames that couldn't be found
    is_ai_generated: bool = False


@dataclass
class GenealogyStats:
    """Statistics from a genealogy building session."""
    images_processed: int = 0
    relationships_created: int = 0
    sources_resolved: int = 0
    sources_unresolved: int = 0
    failed: int = 0
    unresolved_filenames: list[str] = field(default_factory=list)


# Node types that load images from files
IMAGE_LOADER_NODES = {
    "LoadImage": "image",
    "LoadImageMask": "image",
    "VHS_LoadImagePath": "image",
    "Load image with metadata [Crystools]": "image",
    # Note: "Load Image Batch" uses glob patterns, not specific files - skip for now
}

# Node types that produce final output (trace backwards from these)
OUTPUT_NODE_TYPES = {
    "SaveImage",
    "PreviewImage",
    "VHS_VideoCombine",
    "SaveImageWebsocket",
    "Image Batch Manager",
}


def extract_source_images_from_prompt(
    prompt_data: dict,
    workflow_data: Optional[dict] = None
) -> list[str]:
    """
    Extract source image filenames that are ACTUALLY USED in the workflow.

    Only includes images from loader nodes that:
    1. Are connected to an output node (SaveImage, PreviewImage, etc.)
    2. Are not bypassed/disabled
    3. Are not behind a bypassed node (full graph trace)

    Args:
        prompt_data: The ComfyUI prompt data dict
        workflow_data: Optional workflow data for bypass detection

    Returns:
        Deduplicated list of filenames for source images actually used.
    """
    # Get bypassed nodes first (needed for graph trace)
    bypassed_nodes = get_bypassed_nodes(workflow_data) if workflow_data else set()

    # Get nodes connected to output (stops at bypassed nodes)
    connected_nodes = get_connected_nodes(prompt_data, bypassed_nodes)

    sources = []
    for node_id, node_data in prompt_data.items():
        if not isinstance(node_data, dict):
            continue

        # Skip if not connected to output
        if node_id not in connected_nodes:
            continue

        class_type = node_data.get("class_type", "")

        # Check if this is a known image loader node
        if class_type not in IMAGE_LOADER_NODES:
            continue

        input_key = IMAGE_LOADER_NODES[class_type]
        inputs = node_data.get("inputs", {})

        if input_key in inputs:
            value = inputs[input_key]
            # Must be a string (filename), not a list (node connection)
            if isinstance(value, str) and _is_image_filename(value):
                sources.append(value)

    # Dedupe while preserving order
    return list(dict.fromkeys(sources))


def extract_workflow_hash(prompt_data: dict) -> str:
    """
    Generate a hash representing the workflow structure.

    Used to identify siblings (multiple outputs from same workflow).
    Excludes variable elements like seeds and filenames.
    """
    # Create a simplified representation of the workflow structure
    structure = []

    for node_id, node_data in sorted(prompt_data.items()):
        if isinstance(node_data, dict):
            # Include class type and connection structure, not values
            class_type = node_data.get("class_type", "")
            inputs = node_data.get("inputs", {})

            # Get connection structure (which nodes connect to which)
            connections = []
            for key, value in sorted(inputs.items()):
                if isinstance(value, list) and len(value) == 2:
                    # This is a node connection [node_id, output_index]
                    connections.append(f"{key}:{value[0]}:{value[1]}")

            structure.append(f"{class_type}|{'|'.join(connections)}")

    structure_str = "||".join(structure)
    return hashlib.sha256(structure_str.encode()).hexdigest()[:16]


def _is_image_filename(value: str) -> bool:
    """Check if a string looks like an image filename."""
    if not value:
        return False

    image_extensions = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tiff"}
    lower = value.lower()
    return any(lower.endswith(ext) for ext in image_extensions)


def get_bypassed_nodes(workflow_data: dict) -> set[int]:
    """Get IDs of all bypassed/disabled nodes from workflow data.

    In ComfyUI, nodes can be bypassed in two ways:
    - "disabled": true (older format)
    - "mode": 4 (newer format, 4 = bypassed)
    """
    bypassed = set()
    if not workflow_data:
        return bypassed

    for node in workflow_data.get("nodes", []):
        node_id = node.get("id")
        if node_id is None:
            continue
        # Check both bypass indicators
        if node.get("disabled") or node.get("mode") == 4:
            bypassed.add(node_id)

    return bypassed


def get_connected_nodes(prompt_data: dict, bypassed_nodes: set[int]) -> set[str]:
    """Trace backwards from output nodes to find all connected node IDs.

    Stops at bypassed nodes - so if LoadImage → BypassedNode → Output,
    the LoadImage won't be included because we don't trace through bypassed nodes.

    Args:
        prompt_data: The ComfyUI prompt data dict (node_id -> node_data)
        bypassed_nodes: Set of node IDs that are bypassed/disabled

    Returns:
        Set of node IDs that are connected to an output
    """
    connected = set()

    def trace_node(node_id: str):
        if node_id in connected:
            return

        # Stop at bypassed nodes - don't trace through them
        try:
            if int(node_id) in bypassed_nodes:
                return
        except (ValueError, TypeError):
            pass

        connected.add(node_id)

        node = prompt_data.get(node_id)
        if not node or not isinstance(node, dict):
            return

        # Trace all input connections
        for input_val in node.get("inputs", {}).values():
            if isinstance(input_val, list) and len(input_val) == 2:
                # This is a connection: [node_id, output_index]
                trace_node(str(input_val[0]))

    # Start from all output nodes
    for node_id, node in prompt_data.items():
        if isinstance(node, dict) and node.get("class_type") in OUTPUT_NODE_TYPES:
            trace_node(node_id)

    return connected


def extract_prompt_from_png(image_path: Path) -> tuple[Optional[dict], Optional[dict]]:
    """Extract ComfyUI prompt and workflow data from a PNG file.

    Returns:
        Tuple of (prompt_data, workflow_data). Either or both can be None.
    """
    try:
        with Image.open(image_path) as img:
            prompt_data = None
            workflow_data = None

            prompt_json = img.info.get("prompt")
            if prompt_json:
                prompt_data = json.loads(prompt_json)

            workflow_json = img.info.get("workflow")
            if workflow_json:
                workflow_data = json.loads(workflow_json)

            return prompt_data, workflow_data
    except Exception as e:
        logger.debug(f"Failed to extract prompt from {image_path}: {e}")
    return None, None


class GenealogyBuilder:
    """Builds genealogy relationships from Eagle items."""

    def __init__(
        self,
        db: GenealogyDatabase,
        eagle_client: EagleClient,
        input_directories: list[Path] = None,
    ):
        """
        Initialize the genealogy builder.

        Args:
            db: Genealogy database instance
            eagle_client: Eagle client for fetching items
            input_directories: Additional directories to search for source images
        """
        self.db = db
        self.eagle = eagle_client
        self.input_directories = input_directories or []

        # Cache for filename -> image_id lookups
        self._filename_cache: dict[str, int] = {}
        # Cache for Eagle items by filename
        self._eagle_filename_map: dict[str, EagleItem] = {}

    async def build_filename_index(self, eagle_items: list[EagleItem], library_path: Path):
        """
        Build an index of filenames to Eagle items.

        This allows resolving source image references to actual items.
        """
        self._eagle_filename_map = {}

        for item in eagle_items:
            # Index by full filename with extension
            full_name = f"{item.name}.{item.ext}"
            self._eagle_filename_map[full_name] = item

            # Also index by name only (without extension) for fuzzy matching
            self._eagle_filename_map[item.name] = item

    def resolve_source_filename(
        self,
        filename: str,
        library_path: Path,
    ) -> Optional[int]:
        """
        Resolve a source filename to an image ID in the database.

        Searches in order:
        1. Cache of already-resolved filenames
        2. Eagle library items
        3. Input directories on disk

        Returns the database image ID if found, None otherwise.
        """
        # Check cache first
        if filename in self._filename_cache:
            return self._filename_cache[filename]

        # Try to find in Eagle items
        eagle_item = self._eagle_filename_map.get(filename)
        if eagle_item:
            # Create/update image node for this Eagle item
            image_id = self.db.get_or_create_image(
                filename=filename,
                eagle_item_id=eagle_item.id,
                is_ai_generated=False,  # Will be updated if we process it
            )
            self._filename_cache[filename] = image_id
            return image_id

        # Try to find in input directories
        for input_dir in self.input_directories:
            potential_path = input_dir / filename
            if potential_path.exists():
                image_id = self.db.get_or_create_image(
                    filename=filename,
                    filepath=str(potential_path),
                    is_ai_generated=False,
                )
                self._filename_cache[filename] = image_id
                return image_id

        return None

    async def process_item(
        self,
        item: EagleItem,
        library_path: Path,
        is_blog_post: bool = False,
    ) -> Optional[GenealogyResult]:
        """
        Process a single Eagle item for genealogy relationships.

        Extracts ComfyUI metadata, finds source images, and creates relationships.

        Args:
            item: Eagle item to process
            library_path: Path to the Eagle library
            is_blog_post: Whether this item is a blog post

        Returns:
            GenealogyResult with processing details, or None if no metadata
        """
        # Get the image file path
        image_path = self.eagle.get_image_path(item, library_path)

        if not image_path.exists():
            return None

        # Extract prompt and workflow data
        prompt_data, workflow_data = extract_prompt_from_png(image_path)

        # Create/update the image node for this item
        filename = f"{item.name}.{item.ext}"
        image = ImageNode(
            filename=filename,
            filepath=str(image_path),
            eagle_item_id=item.id,
            is_blog_post=is_blog_post,
            is_ai_generated=prompt_data is not None,
        )
        image_id = self.db.upsert_image(image)

        if not prompt_data:
            # No ComfyUI metadata - just register the image
            return GenealogyResult(
                image_id=image_id,
                filename=filename,
                source_count=0,
                sources_resolved=0,
                is_ai_generated=False,
            )

        # Extract source images (uses graph tracing to find only connected nodes)
        source_filenames = extract_source_images_from_prompt(prompt_data, workflow_data)

        result = GenealogyResult(
            image_id=image_id,
            filename=filename,
            source_count=len(source_filenames),
            sources_resolved=0,
            is_ai_generated=True,
        )

        # Get workflow hash for sibling detection
        workflow_hash = extract_workflow_hash(prompt_data)

        # Resolve and create relationships for each source
        for source_filename in source_filenames:
            source_id = self.resolve_source_filename(source_filename, library_path)

            if source_id:
                # Create parent-child relationship
                self.db.add_relationship(
                    parent_id=source_id,
                    child_id=image_id,
                    workflow_hash=workflow_hash,
                )
                result.sources_resolved += 1
            else:
                result.sources_unresolved.append(source_filename)

        return result

    async def process_folder(
        self,
        folder_id: str,
        is_blog_folder: bool = False,
        progress_callback=None,
    ) -> GenealogyStats:
        """
        Process all items in an Eagle folder for genealogy.

        Args:
            folder_id: Eagle folder ID
            is_blog_folder: Whether items in this folder are blog posts
            progress_callback: Optional callback(current, total, item_name)

        Returns:
            GenealogyStats with overall processing statistics
        """
        stats = GenealogyStats()

        logger.info(f"Starting genealogy for folder {folder_id}")

        # Get library path and items
        library_path = await self.eagle.get_library_path()
        items = await self.eagle.get_items(folder_id)

        # Build filename index for source resolution
        # Get all items from the ComfyUI folder for better resolution
        all_folders = await self.eagle.get_folders()
        comfyui_folder = self.eagle.find_folder_by_name(all_folders, "ComfyUI")

        all_items = list(items)  # Start with the folder we're processing
        if comfyui_folder and comfyui_folder.id != folder_id:
            comfyui_items = await self.eagle.get_items(comfyui_folder.id)
            all_items.extend(comfyui_items)

        await self.build_filename_index(all_items, library_path)

        # Process each item
        total = len(items)
        for i, item in enumerate(items):
            if progress_callback:
                progress_callback(i + 1, total, item.name)

            # Only process image files
            if item.ext.lower() not in ["png", "jpg", "jpeg", "webp"]:
                continue

            try:
                result = await self.process_item(
                    item,
                    library_path,
                    is_blog_post=is_blog_folder,
                )

                if result:
                    stats.images_processed += 1
                    stats.sources_resolved += result.sources_resolved
                    stats.sources_unresolved += len(result.sources_unresolved)
                    stats.unresolved_filenames.extend(result.sources_unresolved)

                    # Count relationships (one per resolved source)
                    stats.relationships_created += result.sources_resolved
            except Exception as e:
                stats.failed += 1
                logger.error(f"Failed to process {item.name}: {e}", exc_info=True)

        # Deduplicate unresolved filenames
        stats.unresolved_filenames = list(set(stats.unresolved_filenames))

        logger.info(f"Completed: {stats.images_processed} processed, {stats.failed} failed")

        return stats


async def build_genealogy(
    folder_id: str,
    db_path: Path = None,
    input_directories: list[Path] = None,
    is_blog_folder: bool = False,
    progress_callback=None,
) -> GenealogyStats:
    """
    Convenience function to build genealogy for a folder.

    Args:
        folder_id: Eagle folder ID to process
        db_path: Path to genealogy database (default: genealogy.db)
        input_directories: Additional directories to search for sources
        is_blog_folder: Whether items are blog posts
        progress_callback: Optional progress callback

    Returns:
        GenealogyStats with processing results
    """
    from .eagle_client import get_eagle_client

    db = get_genealogy_database(db_path)
    eagle = get_eagle_client()

    builder = GenealogyBuilder(
        db=db,
        eagle_client=eagle,
        input_directories=input_directories or [],
    )

    return await builder.process_folder(
        folder_id=folder_id,
        is_blog_folder=is_blog_folder,
        progress_callback=progress_callback,
    )
