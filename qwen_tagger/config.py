"""Configuration management for qwen-tagger."""

import json
from pathlib import Path
from typing import Optional, Literal
from pydantic import BaseModel, Field


# Valid tag categories for structured tagging
VALID_CATEGORIES = {
    # Reference profile categories
    "artist", "period", "movement", "subject", "medium", "style",
    "technique", "composition", "palette", "mood",
    # Work profile categories
    "genre", "lighting", "detail",
    # ComfyUI metadata categories
    "ai"
}


class Config(BaseModel):
    """Application configuration."""

    # Ollama settings
    ollama_host: str = "http://localhost:11434"
    model_name: str = "qwen3-vl:8b"

    # Eagle settings
    eagle_host: str = "http://localhost:41595"

    # Processing settings
    max_retries: int = 3
    retry_delay: float = 2.0
    image_max_dimension: int = 1024  # Resize large images for performance

    # Database
    database_path: Path = Field(default_factory=lambda: Path("qwen_tagger.db"))

    # Prompts directory
    prompts_dir: Path = Field(default_factory=lambda: Path(__file__).parent.parent / "prompts")

    # Vocabulary file path
    vocabulary_path: Path = Field(default_factory=lambda: Path(__file__).parent.parent / "vocabulary.json")

    # Supported image extensions
    supported_extensions: tuple[str, ...] = (
        ".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tiff"
    )


class ProcessingOptions(BaseModel):
    """Options for a processing run."""

    folder_id: str
    profile: Literal["reference", "work"] = "reference"

    # What to generate
    generate_tags: bool = True
    generate_caption: bool = False

    # Processing limits
    limit: int = 0  # 0 = no limit
    skip_existing: bool = True  # Skip items already processed


def get_prompt_path(prompts_dir: Path, profile: str, prompt_type: str) -> Path:
    """Get the path to a prompt file.

    Args:
        prompts_dir: Directory containing prompt files
        profile: 'reference' or 'work'
        prompt_type: 'tags' or 'caption'

    Returns:
        Path to the prompt file
    """
    filename = f"{profile}_{prompt_type}.txt"
    return prompts_dir / filename


def load_prompt(prompts_dir: Path, profile: str, prompt_type: str) -> str:
    """Load a prompt from file.

    Args:
        prompts_dir: Directory containing prompt files
        profile: 'reference' or 'work'
        prompt_type: 'tags' or 'caption'

    Returns:
        The prompt text
    """
    path = get_prompt_path(prompts_dir, profile, prompt_type)
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8").strip()


def get_default_config() -> Config:
    """Get the default configuration."""
    return Config()


def load_vocabulary(vocabulary_path: Path) -> dict[str, list[str]]:
    """Load the vocabulary file.

    Args:
        vocabulary_path: Path to vocabulary.json

    Returns:
        Dictionary mapping category names to lists of valid terms
    """
    if not vocabulary_path.exists():
        return {}
    with open(vocabulary_path, "r", encoding="utf-8") as f:
        return json.load(f)
