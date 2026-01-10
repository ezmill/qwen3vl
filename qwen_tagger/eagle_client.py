"""Eagle API client for interacting with the Eagle app."""

import httpx
from pathlib import Path
from typing import Optional
from pydantic import BaseModel


class EagleItem(BaseModel):
    """Represents an item in Eagle."""
    id: str
    name: str
    ext: str
    size: int
    tags: list[str] = []
    annotation: str = ""
    url: str = ""  # Source URL if imported from web
    width: Optional[int] = None
    height: Optional[int] = None
    mtime: Optional[int] = None  # File modification time
    modificationTime: Optional[int] = None  # Eagle's modification time


class EagleFolder(BaseModel):
    """Represents a folder in Eagle."""
    id: str
    name: str
    children: list["EagleFolder"] = []
    tags: list[str] = []
    modificationTime: Optional[int] = None


class EagleClient:
    """Client for interacting with the Eagle app API."""

    BASE_URL = "http://localhost:41595/api"

    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url
        self._library_path: Optional[Path] = None

    async def check_connection(self) -> bool:
        """Check if Eagle is running and accessible."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(f"{self.base_url}/application/info")
                response.raise_for_status()
                return True
        except (httpx.ConnectError, httpx.HTTPError):
            return False

    async def get_library_path(self) -> Path:
        """Get the path to the current Eagle library."""
        if self._library_path:
            return self._library_path

        async with httpx.AsyncClient() as client:
            # Use library/info endpoint - has the actual current library path
            response = await client.get(f"{self.base_url}/library/info")
            response.raise_for_status()
            data = response.json()
            if data.get("status") == "success" and data.get("data"):
                library_data = data["data"].get("library", {})
                if library_data.get("path"):
                    self._library_path = Path(library_data["path"])
                    return self._library_path
            raise RuntimeError("Could not get Eagle library path")

    async def get_folders(self) -> list[EagleFolder]:
        """Get all folders from Eagle (nested hierarchy)."""
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{self.base_url}/folder/list")
            response.raise_for_status()
            data = response.json()

            if data.get("status") == "success" and isinstance(data.get("data"), list):
                return [EagleFolder.model_validate(f) for f in data["data"]]
            return []

    async def get_items(self, folder_id: str, limit: int = 0) -> list[EagleItem]:
        """Get items in a specific folder.

        Args:
            folder_id: The Eagle folder ID
            limit: Max items to return (0 = unlimited)
        """
        all_items = []

        async with httpx.AsyncClient() as client:
            # Eagle API defaults to 200, use high limit to get all items
            url = f"{self.base_url}/item/list?folders={folder_id}&limit=10000"
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()

            if data.get("status") == "success" and isinstance(data.get("data"), list):
                all_items = [EagleItem.model_validate(item) for item in data["data"]]

            # Sort by custom order within folder (if available)
            def get_sort_order(item):
                extra = getattr(item, 'model_extra', None) or {}
                order_dict = extra.get("order", {}) or {}
                return float(order_dict.get(folder_id, 0))

            all_items.sort(key=get_sort_order)

            if limit > 0:
                all_items = all_items[:limit]

            return all_items

    async def update_item_tags(self, item_id: str, tags: list[str]) -> bool:
        """Update tags for an item.

        Args:
            item_id: The Eagle item ID
            tags: New list of tags to set
        """
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/item/update",
                json={"id": item_id, "tags": tags}
            )
            response.raise_for_status()
            data = response.json()
            return data.get("status") == "success"

    async def get_item_info(self, item_id: str) -> Optional[EagleItem]:
        """Get info for a specific item."""
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{self.base_url}/item/info?id={item_id}")
            response.raise_for_status()
            data = response.json()

            if data.get("status") == "success" and data.get("data"):
                return EagleItem.model_validate(data["data"])
            return None

    def get_image_path(self, item: EagleItem, library_path: Path) -> Path:
        """Get the file path for an Eagle item.

        Path pattern: {libraryPath}/images/{itemId}.info/{name}.{ext}
        """
        return library_path / "images" / f"{item.id}.info" / f"{item.name}.{item.ext}"

    def find_folder_by_id(self, folders: list[EagleFolder], folder_id: str) -> Optional[EagleFolder]:
        """Recursively find a folder by ID."""
        for folder in folders:
            if folder.id == folder_id:
                return folder
            if folder.children:
                found = self.find_folder_by_id(folder.children, folder_id)
                if found:
                    return found
        return None

    def find_folder_by_name(self, folders: list[EagleFolder], name: str) -> Optional[EagleFolder]:
        """Recursively find a folder by name (partial match)."""
        for folder in folders:
            if name.lower() in folder.name.lower():
                return folder
            if folder.children:
                found = self.find_folder_by_name(folder.children, name)
                if found:
                    return found
        return None


# Convenience function for sync usage
def get_eagle_client() -> EagleClient:
    """Get an Eagle client instance."""
    return EagleClient()
