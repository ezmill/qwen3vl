"""Ollama client for Qwen3-VL vision model."""

import base64
import asyncio
from pathlib import Path
from typing import Optional

import ollama
from ollama import AsyncClient
from PIL import Image
import io


class OllamaClient:
    """Client for interacting with Qwen3-VL via Ollama."""

    DEFAULT_MODEL = "qwen3-vl:8b"

    def __init__(self, model: str = DEFAULT_MODEL, host: str = "http://localhost:11434"):
        self.model = model
        self.host = host
        self._client = AsyncClient(host=host)

    async def check_model_available(self) -> bool:
        """Check if the model is available locally."""
        try:
            models = await self._client.list()
            model_names = [m.model for m in models.models]
            # Check for exact match or partial match (e.g., "qwen3-vl:8b" in "qwen3-vl:8b")
            return any(self.model in name or name in self.model for name in model_names)
        except Exception:
            return False

    async def pull_model(self, progress_callback=None):
        """Pull the model if not available."""
        async for progress in await self._client.pull(self.model, stream=True):
            if progress_callback:
                progress_callback(progress)

    def _encode_image(self, image_path: Path, max_dimension: int = 1024) -> str:
        """Encode an image to base64, resizing if needed.

        Args:
            image_path: Path to the image file
            max_dimension: Maximum width/height (for performance)

        Returns:
            Base64-encoded image string
        """
        with Image.open(image_path) as img:
            # Convert to RGB if necessary (handles RGBA, P mode, etc.)
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")

            # Resize if larger than max dimension
            if max(img.size) > max_dimension:
                ratio = max_dimension / max(img.size)
                new_size = (int(img.width * ratio), int(img.height * ratio))
                img = img.resize(new_size, Image.Resampling.LANCZOS)

            # Encode to base64
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=85)
            return base64.b64encode(buffer.getvalue()).decode("utf-8")

    async def generate(
        self,
        image_path: Path,
        prompt: str,
        max_retries: int = 3,
        retry_delay: float = 2.0
    ) -> str:
        """Generate a response for an image with a prompt.

        Args:
            image_path: Path to the image file
            prompt: The prompt to send with the image
            max_retries: Number of retries on failure
            retry_delay: Delay between retries in seconds

        Returns:
            The model's response text
        """
        image_b64 = self._encode_image(image_path)

        last_error = None
        for attempt in range(max_retries):
            try:
                response = await self._client.chat(
                    model=self.model,
                    messages=[
                        {
                            "role": "user",
                            "content": prompt,
                            "images": [image_b64]
                        }
                    ]
                )
                return response.message.content

            except Exception as e:
                last_error = e
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay * (attempt + 1))  # Exponential backoff

        raise RuntimeError(f"Failed after {max_retries} attempts: {last_error}")

    async def generate_tags(self, image_path: Path, prompt: str) -> list[str]:
        """Generate tags for an image and parse the response.

        Args:
            image_path: Path to the image file
            prompt: The tagging prompt

        Returns:
            List of tags parsed from the response (in category:value format)
        """
        response = await self.generate(image_path, prompt)
        return self._parse_structured_tags(response)

    def _parse_structured_tags(self, response: str) -> list[str]:
        """Parse structured category:value tag response into a list.

        Handles the new line-by-line category:value format.
        """
        from .config import VALID_CATEGORIES

        response = response.strip()

        # Handle markdown code block formatting
        if response.startswith("```"):
            lines = response.split("\n")
            # Remove first and last lines if they're code block markers
            if lines[-1].strip() == "```":
                lines = lines[1:-1]
            else:
                lines = lines[1:]
            response = "\n".join(lines)

        tags = []
        for line in response.split("\n"):
            line = line.strip()

            # Skip empty lines and non-tag lines
            if not line or line.startswith("#") or line.startswith("-"):
                continue

            # Must contain a colon for category:value format
            if ":" not in line:
                continue

            # Parse category:value
            parts = line.split(":", 1)
            if len(parts) != 2:
                continue

            category = parts[0].strip().lower()
            value = parts[1].strip().lower()

            # Remove quotes, asterisks, and other formatting
            category = category.strip("\"'*`- ")
            value = value.strip("\"'*`")

            # Validate category
            if category not in VALID_CATEGORIES:
                continue

            # Skip empty values or overly long ones (likely sentences)
            if not value or len(value) > 60:
                continue

            # Format as category:value
            tag = f"{category}:{value}"
            if tag not in tags:  # Avoid duplicates
                tags.append(tag)

        return tags

    def _parse_tags(self, response: str) -> list[str]:
        """Parse a comma-separated tag response into a list (legacy format).

        Handles various formats and cleans up the tags.
        """
        # Remove common prefixes/suffixes the model might add
        response = response.strip()

        # Handle markdown formatting
        if response.startswith("```"):
            lines = response.split("\n")
            response = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])

        # Split by comma and clean up
        tags = []
        for tag in response.split(","):
            tag = tag.strip().lower()
            # Remove quotes, asterisks, and other formatting
            tag = tag.strip("\"'*`")
            # Skip empty tags or overly long ones (likely sentences)
            if tag and len(tag) < 50 and not tag.startswith("tags:"):
                tags.append(tag)

        return tags

    async def generate_caption(self, image_path: Path, prompt: str) -> str:
        """Generate a caption for an image.

        Args:
            image_path: Path to the image file
            prompt: The captioning prompt

        Returns:
            The caption text
        """
        response = await self.generate(image_path, prompt)
        return response.strip()


def get_ollama_client(model: str = OllamaClient.DEFAULT_MODEL) -> OllamaClient:
    """Get an Ollama client instance."""
    return OllamaClient(model=model)
