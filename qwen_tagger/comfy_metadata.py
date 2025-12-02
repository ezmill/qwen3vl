"""ComfyUI PNG metadata extraction.

Extracts simplified, high-value metadata from ComfyUI-generated images:
- Model type (flux, sdxl, wan, etc.)
- Source images (for genealogy/lineage tracking)
- Cloud API nodes (gemini, replicate, etc.)
"""

import json
import re
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
from PIL import Image


@dataclass
class ComfyMetadata:
    """Extracted ComfyUI metadata."""
    model_type: Optional[str] = None  # flux, sdxl, wan, sd15, etc.
    source_images: list[str] = field(default_factory=list)  # Filenames of input images
    cloud_apis: list[str] = field(default_factory=list)  # gemini, replicate, etc.
    has_workflow: bool = False  # Whether the image has ComfyUI metadata

    def to_tags(self, prefix: str = "ai:") -> list[str]:
        """Convert metadata to Eagle tags.

        Returns tags like:
        - ai:model:flux
        - ai:source:my_style_ref.png
        - ai:api:gemini
        """
        tags = []

        if self.model_type:
            tags.append(f"{prefix}model:{self.model_type}")

        for source in self.source_images:
            tags.append(f"{prefix}source:{source}")

        for api in self.cloud_apis:
            tags.append(f"{prefix}api:{api}")

        return tags


# Model type detection patterns
MODEL_PATTERNS = {
    "flux": [r"flux", r"FLUX"],
    "sdxl": [r"sdxl", r"sd_xl", r"stable.?diffusion.?xl"],
    "sd15": [r"sd1\.?5", r"stable.?diffusion.?1\.?5", r"v1-5"],
    "sd21": [r"sd2\.?1", r"stable.?diffusion.?2"],
    "wan": [r"wan", r"WAN"],
    "pony": [r"pony"],
    "hunyuan": [r"hunyuan"],
    "cascade": [r"cascade"],
    "pixart": [r"pixart"],
    "kolors": [r"kolors"],
}

# Cloud API node patterns
CLOUD_API_PATTERNS = {
    "gemini": [r"gemini", r"google"],
    "replicate": [r"replicate"],
    "openai": [r"openai", r"dall-?e", r"gpt-?4"],
    "anthropic": [r"anthropic", r"claude"],
    "stability": [r"stability\.?ai", r"stable.?diffusion.?api"],
    "midjourney": [r"midjourney"],
    "fal": [r"fal\.ai", r"fal_"],
}

# Node types that load images (for source tracking)
IMAGE_LOADER_NODES = [
    "LoadImage",
    "Load Image",
    "LoadImageFromPath",
    "IPAdapterLoadImage",
    "IPAdapter Load Image",
    "PrepImage",
    "PrepImageForClipVision",
    "ControlNetApply",
    "ControlNetApplyAdvanced",
    "LoadImageMask",
    "StyleModelApply",
    "Redux",
    "FluxRedux",
]


def extract_comfy_metadata(image_path: Path) -> ComfyMetadata:
    """Extract ComfyUI metadata from a PNG image.

    Args:
        image_path: Path to the PNG image

    Returns:
        ComfyMetadata with extracted information
    """
    metadata = ComfyMetadata()

    try:
        with Image.open(image_path) as img:
            # ComfyUI stores data in PNG text chunks
            prompt_json = img.info.get("prompt")
            workflow_json = img.info.get("workflow")

            if not prompt_json and not workflow_json:
                return metadata

            metadata.has_workflow = True

            # Parse the JSON data
            prompt_data = json.loads(prompt_json) if prompt_json else {}
            workflow_data = json.loads(workflow_json) if workflow_json else {}

            # Extract model type
            metadata.model_type = _detect_model_type(prompt_data, workflow_data)

            # Extract source images
            metadata.source_images = _extract_source_images(prompt_data, workflow_data)

            # Extract cloud APIs
            metadata.cloud_apis = _detect_cloud_apis(prompt_data, workflow_data)

    except Exception as e:
        # If we can't read metadata, just return empty
        pass

    return metadata


def _detect_model_type(prompt_data: dict, workflow_data: dict) -> Optional[str]:
    """Detect the model type from checkpoint names and node types."""
    # Collect all text to search through
    text_to_search = []

    # Search through prompt data (node configurations)
    for node_id, node_data in prompt_data.items():
        if isinstance(node_data, dict):
            inputs = node_data.get("inputs", {})
            for key, value in inputs.items():
                if isinstance(value, str):
                    text_to_search.append(value.lower())

    # Search through workflow data (node types and titles)
    for node in workflow_data.get("nodes", []):
        if isinstance(node, dict):
            text_to_search.append(node.get("type", "").lower())
            text_to_search.append(node.get("title", "").lower())
            # Check widget values
            for widget in node.get("widgets_values", []):
                if isinstance(widget, str):
                    text_to_search.append(widget.lower())

    # Join all text for searching
    all_text = " ".join(text_to_search)

    # Check each model pattern
    for model_type, patterns in MODEL_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, all_text, re.IGNORECASE):
                return model_type

    return None


def _extract_source_images(prompt_data: dict, workflow_data: dict) -> list[str]:
    """Extract source image filenames from the workflow."""
    source_images = []
    seen = set()

    # Check prompt data for image loader nodes
    for node_id, node_data in prompt_data.items():
        if isinstance(node_data, dict):
            class_type = node_data.get("class_type", "")
            inputs = node_data.get("inputs", {})

            # Check if this is an image loader node
            is_loader = any(loader.lower() in class_type.lower() for loader in IMAGE_LOADER_NODES)

            if is_loader:
                # Look for image filename in inputs
                for key, value in inputs.items():
                    if isinstance(value, str) and _is_image_filename(value):
                        if value not in seen:
                            source_images.append(value)
                            seen.add(value)

    # Also check workflow nodes
    for node in workflow_data.get("nodes", []):
        if isinstance(node, dict):
            node_type = node.get("type", "")

            is_loader = any(loader.lower() in node_type.lower() for loader in IMAGE_LOADER_NODES)

            if is_loader:
                # Check widget values for filenames
                for widget in node.get("widgets_values", []):
                    if isinstance(widget, str) and _is_image_filename(widget):
                        if widget not in seen:
                            source_images.append(widget)
                            seen.add(widget)

    return source_images


def _detect_cloud_apis(prompt_data: dict, workflow_data: dict) -> list[str]:
    """Detect cloud API usage from node types."""
    detected_apis = set()

    # Collect all node types and titles
    node_texts = []

    for node_id, node_data in prompt_data.items():
        if isinstance(node_data, dict):
            node_texts.append(node_data.get("class_type", "").lower())

    for node in workflow_data.get("nodes", []):
        if isinstance(node, dict):
            node_texts.append(node.get("type", "").lower())
            node_texts.append(node.get("title", "").lower())

    all_text = " ".join(node_texts)

    # Check for each cloud API
    for api_name, patterns in CLOUD_API_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, all_text, re.IGNORECASE):
                detected_apis.add(api_name)
                break

    return list(detected_apis)


def _is_image_filename(value: str) -> bool:
    """Check if a string looks like an image filename."""
    if not value:
        return False

    # Common image extensions
    image_extensions = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tiff"}

    # Check if it has an image extension
    lower = value.lower()
    return any(lower.endswith(ext) for ext in image_extensions)


def has_comfy_metadata(image_path: Path) -> bool:
    """Quick check if an image has ComfyUI metadata."""
    try:
        with Image.open(image_path) as img:
            return "prompt" in img.info or "workflow" in img.info
    except Exception:
        return False
