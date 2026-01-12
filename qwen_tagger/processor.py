"""Core processing logic for batch image tagging."""

import asyncio
import time
import traceback
from pathlib import Path
from typing import Optional, Callable
from datetime import datetime

from rich.progress import Progress, TaskID, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
from rich.console import Console

from .eagle_client import EagleClient, EagleItem, EagleFolder
from .ollama_client import OllamaClient
from .database import Database, ItemRecord, ResultRecord, FailureRecord
from .comfy_metadata import extract_comfy_metadata, has_comfy_metadata
from .config import Config, ProcessingOptions, load_prompt
from .utils.signatures import create_content_signature
from .logging_config import get_logger


console = Console()
logger = get_logger(__name__)


class Processor:
    """Main processor for batch image tagging."""

    def __init__(
        self,
        config: Config,
        database: Database,
        eagle_client: EagleClient,
        ollama_client: OllamaClient
    ):
        self.config = config
        self.db = database
        self.eagle = eagle_client
        self.ollama = ollama_client
        self._library_path: Optional[Path] = None

    async def process_folder(
        self,
        options: ProcessingOptions,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        resume_batch_id: Optional[int] = None,
        dry_run: bool = False
    ) -> dict:
        """Process all images in a folder.

        Args:
            options: Processing options (folder_id, profile, etc.)
            progress_callback: Optional callback for progress updates (message, current, total)
            resume_batch_id: If resuming, the existing batch ID to continue
            dry_run: If True, show what would be processed without actually processing

        Returns:
            Dictionary with processing stats
        """
        stats = {
            "total": 0,
            "processed": 0,
            "skipped": 0,
            "failed": 0,
            "new_tags": 0,
            "would_process": 0,
            "would_skip": 0
        }

        logger.info(f"Starting processing for folder {options.folder_id}")

        # Verify Eagle connection
        if not await self.eagle.check_connection():
            raise RuntimeError("Eagle is not running. Please start Eagle and try again.")

        # Get library path
        self._library_path = await self.eagle.get_library_path()

        # Get folder info
        folders = await self.eagle.get_folders()
        folder = self.eagle.find_folder_by_id(folders, options.folder_id)
        if not folder:
            raise ValueError(f"Folder not found: {options.folder_id}")

        console.print(f"[bold]Processing folder:[/bold] {folder.name}")

        # Get items in folder
        items = await self.eagle.get_items(options.folder_id, limit=options.limit)
        stats["total"] = len(items)

        if not items:
            console.print("[yellow]No items found in folder[/yellow]")
            return stats

        console.print(f"[dim]Found {len(items)} items[/dim]")

        # Handle dry run - count what would be processed without processing
        if dry_run:
            logger.info(f"Dry run: checking {len(items)} items in '{folder.name}'")
            for item in items:
                # Build item data for signature
                item_data = {
                    "name": item.name,
                    "size": item.size,
                    "ext": item.ext,
                    "tags": item.tags,
                    "annotation": item.annotation,
                    "mtime": item.mtime
                }
                signature = create_content_signature(item_data)

                # Check if already processed and unchanged
                if options.skip_existing:
                    existing = self.db.get_item_by_eagle_id(item.id)
                    if existing and existing.content_signature == signature and existing.status == "completed":
                        stats["would_skip"] += 1
                    else:
                        stats["would_process"] += 1
                else:
                    stats["would_process"] += 1

            logger.info(f"Dry run complete: would process {stats['would_process']}, would skip {stats['would_skip']}")
            return stats

        # Log batch start for overnight monitoring
        logger.info(f"Batch start: {len(items)} items in '{folder.name}' with profile '{options.profile}'")

        # Track timing for progress logging
        batch_start_time = time.time()
        progress_interval = 100  # Log progress every N items

        # Start or resume batch run tracking
        if resume_batch_id:
            batch_id = resume_batch_id
            logger.info(f"Resuming batch run {batch_id}")
        else:
            batch_id = self.db.start_batch_run(
                options.folder_id,
                folder.name,
                options.profile,
                len(items)
            )
            logger.info(f"Started batch run {batch_id}")

        # Load prompts
        tags_prompt = None
        caption_prompt = None

        if options.generate_tags:
            try:
                tags_prompt = load_prompt(self.config.prompts_dir, options.profile, "tags")
            except FileNotFoundError as e:
                console.print(f"[yellow]Warning: {e}[/yellow]")

        if options.generate_caption:
            try:
                caption_prompt = load_prompt(self.config.prompts_dir, options.profile, "caption")
            except FileNotFoundError as e:
                console.print(f"[yellow]Warning: {e}[/yellow]")

        # Process each item
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            console=console
        ) as progress:
            task = progress.add_task("Processing images...", total=len(items))

            for i, item in enumerate(items):
                progress.update(task, description=f"[cyan]{item.name}[/cyan]")
                logger.debug(f"Processing item {item.id}: {item.name}")

                try:
                    result = await self._process_item(
                        item,
                        options,
                        tags_prompt,
                        caption_prompt
                    )

                    if result == "processed":
                        stats["processed"] += 1
                    elif result == "skipped":
                        stats["skipped"] += 1

                except Exception as e:
                    stats["failed"] += 1
                    logger.error(f"Failed to process {item.name}: {e}", exc_info=True)

                    # Update database with failure
                    self.db.update_item_status(
                        item.id,
                        "failed",
                        str(e)
                    )

                    # Store failure record for post-run analysis
                    failure = FailureRecord(
                        eagle_item_id=item.id,
                        file_name=item.name,
                        error_type=type(e).__name__,
                        error_message=str(e),
                        traceback=traceback.format_exc(),
                        operation="process"
                    )
                    self.db.add_failure(failure)

                progress.advance(task)

                # Update batch progress every 10 items or on last item
                if (i + 1) % 10 == 0 or i == len(items) - 1:
                    self.db.update_batch_progress(
                        batch_id,
                        stats["processed"],
                        stats["skipped"],
                        stats["failed"]
                    )

                # Log progress for overnight monitoring every N items
                if (i + 1) % progress_interval == 0 or i == len(items) - 1:
                    elapsed = time.time() - batch_start_time
                    elapsed_min = elapsed / 60
                    rate = (i + 1) / elapsed_min if elapsed_min > 0 else 0
                    pct = (i + 1) / len(items) * 100
                    logger.info(
                        f"Progress: {i + 1}/{len(items)} ({pct:.1f}%) - "
                        f"Processed: {stats['processed']}, Skipped: {stats['skipped']}, Failed: {stats['failed']} - "
                        f"Elapsed: {int(elapsed_min)}m - Rate: {rate:.0f} items/min"
                    )

                if progress_callback:
                    progress_callback(item.name, i + 1, len(items))

        # Mark batch as completed
        self.db.complete_batch_run(batch_id, "completed")

        # Log final summary with timing
        total_elapsed = time.time() - batch_start_time
        total_min = total_elapsed / 60
        final_rate = len(items) / total_min if total_min > 0 else 0
        logger.info(
            f"Batch complete: {stats['processed']} processed, {stats['skipped']} skipped, "
            f"{stats['failed']} failed - Total: {total_min:.1f}m ({final_rate:.0f} items/min)"
        )
        return stats

    async def _process_item(
        self,
        item: EagleItem,
        options: ProcessingOptions,
        tags_prompt: Optional[str],
        caption_prompt: Optional[str]
    ) -> str:
        """Process a single item.

        Returns: "processed", "skipped", or raises exception
        """
        # Build item data for signature
        item_data = {
            "name": item.name,
            "size": item.size,
            "ext": item.ext,
            "tags": item.tags,
            "annotation": item.annotation,
            "mtime": item.mtime
        }
        signature = create_content_signature(item_data)

        # Check if already processed and unchanged
        if options.skip_existing:
            existing = self.db.get_item_by_eagle_id(item.id)
            if existing and existing.content_signature == signature and existing.status == "completed":
                return "skipped"

        # Get image path
        image_path = self.eagle.get_image_path(item, self._library_path)
        if not image_path.exists():
            raise FileNotFoundError(f"Image file not found: {image_path}")

        # Create/update item record
        item_record = ItemRecord(
            eagle_item_id=item.id,
            eagle_folder_id=options.folder_id,
            file_path=str(image_path),
            file_name=item.name,
            content_signature=signature,
            status="processing"
        )
        item_db_id = self.db.upsert_item(item_record)

        # Generate tags
        if tags_prompt:
            # Inject metadata placeholders into prompt
            formatted_prompt = tags_prompt.replace("{filename}", item.name)
            formatted_prompt = formatted_prompt.replace("{url}", item.url or "")

            tags = await self.ollama.generate_tags(image_path, formatted_prompt)

            # For work profile, also extract ComfyUI metadata
            if options.profile == "work" and item.ext.lower() == "png":
                if has_comfy_metadata(image_path):
                    comfy_meta = extract_comfy_metadata(image_path)
                    comfy_tags = comfy_meta.to_tags(prefix="ai:")
                    tags.extend(comfy_tags)

            # Store result (tags already in category:value format)
            self.db.add_result(ResultRecord(
                item_id=item_db_id,
                prompt_type="tags",
                prompt_text=formatted_prompt,
                response=", ".join(tags),
                model=self.ollama.model,
                synced_to_eagle=False
            ))

        # Generate caption
        if caption_prompt:
            caption = await self.ollama.generate_caption(image_path, caption_prompt)

            self.db.add_result(ResultRecord(
                item_id=item_db_id,
                prompt_type="caption",
                prompt_text=caption_prompt,
                response=caption,
                model=self.ollama.model,
                synced_to_eagle=False
            ))

        # Mark as completed
        self.db.update_item_status(item.id, "completed")

        return "processed"

    async def sync_to_eagle(self, folder_id: Optional[str] = None) -> dict:
        """Sync generated tags back to Eagle.

        Args:
            folder_id: Optional folder to sync (None = all)

        Returns:
            Dictionary with sync stats
        """
        stats = {
            "synced": 0,
            "failed": 0,
            "skipped": 0
        }

        # Verify Eagle connection
        if not await self.eagle.check_connection():
            raise RuntimeError("Eagle is not running. Please start Eagle and try again.")

        # Get unsynced results (tags only for now)
        unsynced = self.db.get_unsynced_results(folder_id)
        tag_results = [(item, result) for item, result in unsynced if result.prompt_type == "tags"]

        if not tag_results:
            console.print("[yellow]No unsynced tags to push[/yellow]")
            return stats

        logger.info(f"Syncing {len(tag_results)} items to Eagle")
        console.print(f"[bold]Syncing {len(tag_results)} items to Eagle...[/bold]")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=console
        ) as progress:
            task = progress.add_task("Syncing...", total=len(tag_results))

            for item_record, result_record in tag_results:
                progress.update(task, description=f"[cyan]{item_record.file_name}[/cyan]")

                try:
                    # Get current tags from Eagle
                    eagle_item = await self.eagle.get_item_info(item_record.eagle_item_id)
                    if not eagle_item:
                        stats["skipped"] += 1
                        progress.advance(task)
                        continue

                    existing_tags = set(eagle_item.tags)

                    # Parse new tags from result
                    new_tags = [t.strip() for t in result_record.response.split(",") if t.strip()]

                    # Merge: add new tags to existing (no duplicates)
                    merged_tags = list(existing_tags | set(new_tags))

                    # Update Eagle
                    success = await self.eagle.update_item_tags(
                        item_record.eagle_item_id,
                        merged_tags
                    )

                    if success:
                        self.db.mark_result_synced(result_record.id)
                        stats["synced"] += 1
                    else:
                        stats["failed"] += 1

                except Exception as e:
                    logger.error(f"Failed to sync {item_record.file_name}: {e}", exc_info=True)
                    stats["failed"] += 1

                    # Store failure record for post-run analysis
                    failure = FailureRecord(
                        eagle_item_id=item_record.eagle_item_id,
                        file_name=item_record.file_name,
                        error_type=type(e).__name__,
                        error_message=str(e),
                        traceback=traceback.format_exc(),
                        operation="sync"
                    )
                    self.db.add_failure(failure)

                progress.advance(task)

        logger.info(f"Sync complete: {stats['synced']} synced, {stats['failed']} failed")
        return stats


async def create_processor(config: Optional[Config] = None) -> Processor:
    """Create a processor instance with all dependencies."""
    from .config import get_default_config
    from .database import get_database
    from .eagle_client import get_eagle_client
    from .ollama_client import get_ollama_client

    if config is None:
        config = get_default_config()

    return Processor(
        config=config,
        database=get_database(config.database_path),
        eagle_client=get_eagle_client(),
        ollama_client=get_ollama_client(config.model_name)
    )
