"""CLI interface for qwen-tagger."""

import asyncio
import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn

from .config import Config, ProcessingOptions, get_default_config
from .database import get_database
from .eagle_client import get_eagle_client
from .ollama_client import get_ollama_client
from .processor import create_processor
from .logging_config import setup_logging, get_logger

app = typer.Typer(
    name="qwen-tagger",
    help="Batch image captioning/tagging with Qwen3-VL via Ollama, integrated with Eagle",
    no_args_is_help=True
)

# Genealogy subcommand group
genealogy_app = typer.Typer(
    name="genealogy",
    help="Build and explore image genealogy relationships",
    no_args_is_help=True
)
app.add_typer(genealogy_app, name="genealogy")

console = Console()


@app.callback()
def main(
    log_level: str = typer.Option(
        "INFO",
        "--log-level",
        help="Log level: DEBUG, INFO, WARNING, ERROR"
    ),
    log_file: Optional[Path] = typer.Option(
        None,
        "--log-file",
        help="Log file path (default: qwen_tagger.log)"
    ),
):
    """Batch image captioning/tagging with Qwen3-VL via Ollama, integrated with Eagle."""
    setup_logging(level=log_level, log_file=log_file)


def run_async(coro):
    """Helper to run async functions."""
    return asyncio.get_event_loop().run_until_complete(coro)


@app.command()
def process(
    folder_id: Optional[str] = typer.Option(None, "--folder-id", "-f", help="Eagle folder ID to process"),
    profile: str = typer.Option("reference", "--profile", "-p", help="Tagging profile: 'reference' or 'work'"),
    tags: bool = typer.Option(True, "--tags/--no-tags", help="Generate tags"),
    caption: bool = typer.Option(False, "--caption/--no-caption", help="Generate captions"),
    limit: int = typer.Option(0, "--limit", "-l", help="Limit number of items (0 = no limit)"),
    skip_existing: bool = typer.Option(True, "--skip-existing/--reprocess", help="Skip already processed items"),
    resume: bool = typer.Option(False, "--resume", "-r", help="Resume last interrupted batch"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would be processed without processing"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Database path")
):
    """Process images in an Eagle folder with AI tagging."""

    config = get_default_config()
    if db_path:
        config.database_path = db_path

    # Handle resume logic
    resume_batch_id: Optional[int] = None
    effective_folder_id = folder_id
    effective_profile = profile

    if resume:
        db = get_database(config.database_path)
        incomplete = db.get_incomplete_batch(folder_id)

        if not incomplete:
            if folder_id:
                console.print(f"[red]No incomplete batch found for folder {folder_id}[/red]")
            else:
                console.print("[red]No incomplete batch found[/red]")
            raise typer.Exit(1)

        # Use batch's folder and profile
        resume_batch_id = incomplete.id
        effective_folder_id = incomplete.eagle_folder_id
        effective_profile = incomplete.profile

        progress_pct = (incomplete.processed_count + incomplete.skipped_count) / incomplete.total_items * 100
        console.print(f"[bold]Resuming batch from {incomplete.folder_name}[/bold]")
        console.print(f"[dim]Progress: {incomplete.processed_count + incomplete.skipped_count}/{incomplete.total_items} ({progress_pct:.0f}%)[/dim]")

    elif not folder_id:
        console.print("[red]--folder-id is required (or use --resume to continue an interrupted batch)[/red]")
        raise typer.Exit(1)

    if effective_profile not in ("reference", "work"):
        console.print(f"[red]Invalid profile: {effective_profile}. Use 'reference' or 'work'[/red]")
        raise typer.Exit(1)

    options = ProcessingOptions(
        folder_id=effective_folder_id,
        profile=effective_profile,
        generate_tags=tags,
        generate_caption=caption,
        limit=limit,
        skip_existing=skip_existing
    )

    async def _process():
        processor = await create_processor(config)

        # Check if model is available
        if not await processor.ollama.check_model_available():
            console.print(f"[yellow]Model {processor.ollama.model} not found. Pulling...[/yellow]")
            console.print("[dim]This may take a few minutes on first run.[/dim]")
            # Note: Could add progress here for model pull

        stats = await processor.process_folder(
            options,
            resume_batch_id=resume_batch_id,
            dry_run=dry_run
        )

        # Print summary
        console.print()
        if dry_run:
            table = Table(title="Dry Run Summary")
        else:
            table = Table(title="Processing Complete")
        table.add_column("Metric", style="cyan")
        table.add_column("Count", style="green")

        table.add_row("Total items", str(stats["total"]))
        if dry_run:
            table.add_row("Would process", str(stats["would_process"]))
            table.add_row("Would skip", str(stats["would_skip"]))
        else:
            table.add_row("Processed", str(stats["processed"]))
            table.add_row("Skipped (unchanged)", str(stats["skipped"]))
            table.add_row("Failed", str(stats["failed"]))

        console.print(table)

        if dry_run:
            console.print()
            console.print("[dim]Remove --dry-run to actually process[/dim]")
        elif stats["processed"] > 0:
            console.print()
            console.print("[dim]Run 'qwen-tagger sync' to push tags to Eagle[/dim]")

    run_async(_process())


@app.command()
def sync(
    folder_id: Optional[str] = typer.Option(None, "--folder-id", "-f", help="Sync specific folder only"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Database path")
):
    """Sync generated tags back to Eagle."""

    config = get_default_config()
    if db_path:
        config.database_path = db_path

    async def _sync():
        processor = await create_processor(config)
        stats = await processor.sync_to_eagle(folder_id)

        # Print summary
        console.print()
        table = Table(title="Sync Complete")
        table.add_column("Metric", style="cyan")
        table.add_column("Count", style="green")

        table.add_row("Synced", str(stats["synced"]))
        table.add_row("Skipped", str(stats["skipped"]))
        table.add_row("Failed", str(stats["failed"]))

        console.print(table)

    run_async(_sync())


@app.command()
def status(
    folder_id: Optional[str] = typer.Option(None, "--folder-id", "-f", help="Show status for specific folder"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Database path")
):
    """Show processing statistics."""

    config = get_default_config()
    if db_path:
        config.database_path = db_path

    db = get_database(config.database_path)
    stats = db.get_stats(folder_id)

    table = Table(title="Processing Status" + (f" (Folder: {folder_id})" if folder_id else ""))
    table.add_column("Metric", style="cyan")
    table.add_column("Count", style="green")

    table.add_row("Total items", str(stats["total"]))
    table.add_row("Pending", str(stats["pending"]))
    table.add_row("Completed", str(stats["completed"]))
    table.add_row("Failed", str(stats["failed"]))
    table.add_row("Unsynced results", str(stats["unsynced_results"]))

    console.print(table)

    # Show failure count for morning review
    failure_count = db.count_failures()
    if failure_count > 0:
        console.print()
        console.print(f"[yellow]Failures: {failure_count}[/yellow] — Run [bold]qwen-tagger failures[/bold] to review")

    # Show resumable batch if any
    incomplete = db.get_incomplete_batch(folder_id)
    if incomplete:
        console.print()
        console.print("[yellow]Resumable batch found:[/yellow]")
        console.print(f"  Folder: {incomplete.folder_name}")
        progress = incomplete.processed_count + incomplete.skipped_count
        console.print(f"  Progress: {progress}/{incomplete.total_items}")
        console.print(f"  Started: {str(incomplete.started_at)[:19]}")
        console.print()
        console.print("[dim]Run 'qwen-tagger process --resume' to continue[/dim]")

    # Show recent batch history
    history = db.get_batch_history(limit=5)
    if history:
        console.print()
        history_table = Table(title="Recent Batches")
        history_table.add_column("Folder", style="cyan")
        history_table.add_column("Status", style="green")
        history_table.add_column("Progress", style="yellow")
        history_table.add_column("Started", style="dim")

        for batch in history:
            status_style = "green" if batch.status == "completed" else "yellow" if batch.status == "running" else "red"
            progress = batch.processed_count + batch.skipped_count
            progress_str = f"{progress}/{batch.total_items}"
            started = str(batch.started_at)[:16] if batch.started_at else "N/A"
            history_table.add_row(
                batch.folder_name[:30],
                f"[{status_style}]{batch.status}[/{status_style}]",
                progress_str,
                started
            )

        console.print(history_table)


@app.command()
def failures(
    operation: Optional[str] = typer.Option(None, "--operation", "-o", help="Filter by operation (process, sync)"),
    limit: int = typer.Option(50, "--limit", "-n", help="Maximum failures to show"),
    clear: bool = typer.Option(False, "--clear", help="Clear failures after displaying"),
    detail: bool = typer.Option(False, "--detail", "-d", help="Show full traceback for failures"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Database path")
):
    """View recent processing failures."""

    config = get_default_config()
    if db_path:
        config.database_path = db_path

    db = get_database(config.database_path)
    failure_list = db.get_failures(operation=operation, limit=limit)

    if not failure_list:
        console.print("[green]No failures found[/green]")
        return

    console.print(f"[bold]Found {len(failure_list)} failures[/bold]")
    console.print()

    # If only one failure or --detail flag, show full traceback
    show_detail = detail or len(failure_list) == 1

    if show_detail:
        for failure in failure_list:
            console.print(f"[bold cyan]ID {failure.id}:[/bold cyan] {failure.file_name}")
            console.print(f"  [dim]Operation:[/dim] {failure.operation}")
            console.print(f"  [dim]Error:[/dim] {failure.error_type}: {failure.error_message}")
            console.print(f"  [dim]Time:[/dim] {failure.created_at}")
            if failure.traceback:
                console.print(f"  [dim]Traceback:[/dim]")
                for line in failure.traceback.strip().split('\n'):
                    console.print(f"    [dim]{line}[/dim]")
            console.print()
    else:
        table = Table(title="Recent Failures")
        table.add_column("ID", style="dim")
        table.add_column("File", style="cyan")
        table.add_column("Error Type", style="red")
        table.add_column("Operation", style="yellow")
        table.add_column("Time", style="dim")

        for failure in failure_list:
            # Truncate filename if too long
            filename = failure.file_name
            if len(filename) > 40:
                filename = filename[:37] + "..."

            # Format time
            time_str = str(failure.created_at)[:19] if failure.created_at else "N/A"

            table.add_row(
                str(failure.id),
                filename,
                failure.error_type,
                failure.operation,
                time_str
            )

        console.print(table)

    if clear:
        db.clear_failures(operation=operation)
        cleared_msg = f"operation={operation}" if operation else "all"
        console.print(f"[yellow]Cleared failures ({cleared_msg})[/yellow]")


@app.command()
def reset(
    folder_id: str = typer.Option(..., "--folder-id", "-f", help="Folder to reset"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Database path")
):
    """Reset a folder to reprocess all items."""

    config = get_default_config()
    if db_path:
        config.database_path = db_path

    db = get_database(config.database_path)
    db.reset_folder(folder_id)

    console.print(f"[green]Reset folder {folder_id}. All items will be reprocessed.[/green]")


@app.command()
def folders(
    db_path: Optional[Path] = typer.Option(None, "--db", help="Database path")
):
    """List Eagle folders (requires Eagle to be running)."""

    async def _list_folders():
        eagle = get_eagle_client()

        if not await eagle.check_connection():
            console.print("[red]Eagle is not running. Please start Eagle and try again.[/red]")
            raise typer.Exit(1)

        folders = await eagle.get_folders()

        if not folders:
            console.print("[yellow]No folders found[/yellow]")
            return

        table = Table(title="Eagle Folders")
        table.add_column("Name", style="cyan")
        table.add_column("ID", style="dim")
        table.add_column("Children", style="green")

        def add_folder_rows(folder_list, indent=0):
            for folder in folder_list:
                prefix = "  " * indent
                child_count = len(folder.children) if folder.children else 0
                table.add_row(
                    f"{prefix}{folder.name}",
                    folder.id,
                    str(child_count) if child_count > 0 else ""
                )
                if folder.children:
                    add_folder_rows(folder.children, indent + 1)

        add_folder_rows(folders)
        console.print(table)

    run_async(_list_folders())


@app.command()
def check():
    """Check if Eagle and Ollama are available."""

    async def _check():
        # Check Eagle
        eagle = get_eagle_client()
        eagle_ok = await eagle.check_connection()

        if eagle_ok:
            library_path = await eagle.get_library_path()
            console.print(f"[green][OK][/green] Eagle is running")
            console.print(f"  [dim]Library: {library_path}[/dim]")
        else:
            console.print("[red][X][/red] Eagle is not running")

        # Check Ollama
        ollama = get_ollama_client()
        model_available = await ollama.check_model_available()

        if model_available:
            console.print(f"[green][OK][/green] Ollama model {ollama.model} is available")
        else:
            console.print(f"[yellow][!][/yellow] Ollama model {ollama.model} not found")
            console.print(f"  [dim]Run: ollama pull {ollama.model}[/dim]")

    run_async(_check())


@app.command()
def enrich(
    folder_id: Optional[str] = typer.Option(None, "--folder-id", "-f", help="Enrich specific folder only"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Database path")
):
    """Enrich artist tags with Wikidata information."""
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
    from .wikidata import WikidataClient

    config = get_default_config()
    if db_path:
        config.database_path = db_path

    db = get_database(config.database_path)

    async def _enrich():
        wikidata = WikidataClient()
        stats = {"enriched": 0, "not_found": 0, "no_artist": 0, "failed": 0}

        # Get unsynced results with tags that have artist: tags
        # These are items that haven't been synced yet and can be enriched
        all_results = db.get_unsynced_results(folder_id)

        # Extract unique artist names from tags
        artist_cache: dict[str, Optional[dict]] = {}

        items_to_enrich = []
        for item, result in all_results:
            if result.prompt_type == "tags":
                tags = [t.strip() for t in result.response.split(",")]
                artist_tags = [t for t in tags if t.startswith("artist:")]
                if artist_tags:
                    artist_name = artist_tags[0].split(":", 1)[1].strip()
                    items_to_enrich.append((item, result, artist_name, tags))

        if not items_to_enrich:
            console.print("[yellow]No items with artist tags found to enrich[/yellow]")
            return

        console.print(f"[bold]Enriching {len(items_to_enrich)} items with Wikidata...[/bold]")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=console
        ) as progress:
            task = progress.add_task("Enriching...", total=len(items_to_enrich))

            for item, result, artist_name, current_tags in items_to_enrich:
                progress.update(task, description=f"[cyan]{artist_name}[/cyan]")

                try:
                    # Check cache first
                    if artist_name not in artist_cache:
                        artist_info = await wikidata.search_artist(artist_name)
                        artist_cache[artist_name] = artist_info

                    artist_info = artist_cache[artist_name]

                    if artist_info:
                        # Get new tags from Wikidata
                        new_tags = artist_info.to_tags()

                        # Merge with existing tags (avoid duplicates)
                        existing_set = set(current_tags)
                        for tag in new_tags:
                            if tag not in existing_set:
                                current_tags.append(tag)
                                existing_set.add(tag)

                        # Update result in database
                        db.update_result_response(result.id, ", ".join(current_tags))
                        db.mark_result_unsynced(result.id)  # Mark for re-sync
                        stats["enriched"] += 1
                    else:
                        stats["not_found"] += 1

                except Exception as e:
                    console.print(f"[red]Error enriching {artist_name}: {e}[/red]")
                    stats["failed"] += 1

                progress.advance(task)

        await wikidata.close()

        # Print summary
        console.print()
        table = Table(title="Enrichment Complete")
        table.add_column("Metric", style="cyan")
        table.add_column("Count", style="green")

        table.add_row("Enriched", str(stats["enriched"]))
        table.add_row("Artist not found", str(stats["not_found"]))
        table.add_row("Failed", str(stats["failed"]))

        console.print(table)

        if stats["enriched"] > 0:
            console.print()
            console.print("[dim]Run 'qwen-tagger sync' to push enriched tags to Eagle[/dim]")

    run_async(_enrich())


@app.command("export")
def export_results(
    format: str = typer.Argument("csv", help="Export format: csv"),
    output: Path = typer.Argument(..., help="Output file path"),
    folder_id: Optional[str] = typer.Option(None, "--folder-id", "-f", help="Export specific folder only"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Database path")
):
    """Export results to CSV."""

    if format != "csv":
        console.print(f"[red]Unsupported format: {format}. Only 'csv' is currently supported.[/red]")
        raise typer.Exit(1)

    config = get_default_config()
    if db_path:
        config.database_path = db_path

    db = get_database(config.database_path)

    # Get all results
    import csv

    with open(output, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["eagle_item_id", "file_name", "prompt_type", "response", "model", "synced"])

        # Get all items
        if folder_id:
            items = db.get_items_by_folder(folder_id)
        else:
            # Get all items by querying pending + completed + failed
            items = []
            for status in ["pending", "completed", "failed"]:
                # This is a bit hacky, should add a get_all_items method
                pass

        # For now, just export unsynced results
        unsynced = db.get_unsynced_results(folder_id)
        for item, result in unsynced:
            writer.writerow([
                item.eagle_item_id,
                item.file_name,
                result.prompt_type,
                result.response,
                result.model,
                result.synced_to_eagle
            ])

    console.print(f"[green]Exported to {output}[/green]")


@app.command()
def identify(
    folder_id: Optional[str] = typer.Option(None, "--folder-id", "-f", help="Identify artists in specific folder only"),
    limit: int = typer.Option(0, "--limit", "-l", help="Max items to search (0 = no limit)"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Database path")
):
    """Identify unknown artists/titles via Google reverse image search.

    Searches for items that don't have an artist: tag and tries to find
    the artist and title using Google reverse image search.
    """
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
    from .google_search import get_google_search_client

    config = get_default_config()
    if db_path:
        config.database_path = db_path

    db = get_database(config.database_path)

    async def _identify():
        # Get Eagle library path for image files
        eagle = get_eagle_client()
        if not await eagle.check_connection():
            console.print("[red]Eagle is not running. Please start Eagle and try again.[/red]")
            raise typer.Exit(1)

        library_path = await eagle.get_library_path()
        search_client = get_google_search_client(delay=2.5)

        stats = {"identified": 0, "not_found": 0, "failed": 0, "skipped": 0}

        # Get results WITHOUT artist: tag (regardless of sync status)
        results_without_artist = db.get_results_without_artist(folder_id)

        items_to_identify = []
        for item, result in results_without_artist:
            tags = [t.strip() for t in result.response.split(",")]
            items_to_identify.append((item, result, tags))

        if not items_to_identify:
            console.print("[yellow]No items without artist tags found to identify[/yellow]")
            return

        # Apply limit
        if limit > 0:
            items_to_identify = items_to_identify[:limit]

        console.print(f"[bold]Identifying {len(items_to_identify)} items via Google reverse image search...[/bold]")
        console.print("[dim]This may take a while due to rate limiting (2.5s between requests)[/dim]")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=console
        ) as progress:
            task = progress.add_task("Identifying...", total=len(items_to_identify))

            for item, result, current_tags in items_to_identify:
                progress.update(task, description=f"[cyan]{item.file_name[:40]}...[/cyan]" if len(item.file_name) > 40 else f"[cyan]{item.file_name}[/cyan]")

                try:
                    # Get image path
                    image_path = library_path / "images" / f"{item.eagle_item_id}.info" / f"{item.file_name}"

                    if not image_path.exists():
                        # Try with extension from file_path
                        ext = Path(item.file_path).suffix
                        image_path = library_path / "images" / f"{item.eagle_item_id}.info" / f"{item.file_name}{ext}"

                    if not image_path.exists():
                        stats["skipped"] += 1
                        progress.advance(task)
                        continue

                    # Search Google
                    search_result = search_client.search(image_path)

                    if search_result and (search_result.artist or search_result.title):
                        # Add new tags
                        if search_result.artist:
                            current_tags.insert(0, f"artist:{search_result.artist.lower()}")
                        if search_result.title:
                            # Insert after artist if present, otherwise at start
                            insert_pos = 1 if search_result.artist else 0
                            current_tags.insert(insert_pos, f"title:{search_result.title.lower()}")

                        # Update result in database
                        db.update_result_response(result.id, ", ".join(current_tags))
                        db.mark_result_unsynced(result.id)
                        stats["identified"] += 1

                        console.print(f"  [green]Found:[/green] {search_result.artist or '?'} - {search_result.title or '?'}")
                    else:
                        stats["not_found"] += 1

                except Exception as e:
                    console.print(f"[red]Error identifying {item.file_name}: {e}[/red]")
                    stats["failed"] += 1

                progress.advance(task)

        # Print summary
        console.print()
        table = Table(title="Identification Complete")
        table.add_column("Metric", style="cyan")
        table.add_column("Count", style="green")

        table.add_row("Identified", str(stats["identified"]))
        table.add_row("Not found", str(stats["not_found"]))
        table.add_row("Skipped (no file)", str(stats["skipped"]))
        table.add_row("Failed", str(stats["failed"]))

        console.print(table)

        if stats["identified"] > 0:
            console.print()
            console.print("[dim]Run 'qwen-tagger enrich' to add Wikidata info for found artists[/dim]")
            console.print("[dim]Run 'qwen-tagger sync' to push tags to Eagle[/dim]")

    run_async(_identify())


# =============================================================================
# Genealogy commands
# =============================================================================

@genealogy_app.command("build")
def genealogy_build(
    folder_id: str = typer.Option(..., "--folder-id", "-f", help="Eagle folder ID to process"),
    input_dir: Optional[Path] = typer.Option(None, "--input-dir", "-i", help="Additional input directory to search for sources"),
    is_blog: bool = typer.Option(False, "--blog/--no-blog", help="Mark items as blog posts"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Genealogy database path"),
):
    """Build genealogy relationships for images in an Eagle folder.

    Extracts ComfyUI metadata from images and creates parent-child relationships
    based on source images used in generation.
    """
    from .genealogy import GenealogyBuilder
    from .genealogy_db import get_genealogy_database

    # Default input directory for ComfyUI
    default_input_dir = Path(r"C:\Users\Ezra\Desktop\EM\2024\ComfyUI\input")
    input_directories = [default_input_dir]
    if input_dir:
        input_directories.append(input_dir)

    async def _build():
        eagle = get_eagle_client()

        if not await eagle.check_connection():
            console.print("[red]Eagle is not running. Please start Eagle and try again.[/red]")
            raise typer.Exit(1)

        db = get_genealogy_database(db_path)

        builder = GenealogyBuilder(
            db=db,
            eagle_client=eagle,
            input_directories=input_directories,
        )

        console.print(f"[bold]Building genealogy for folder...[/bold]")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=console
        ) as progress:
            task = None

            def progress_callback(current, total, name):
                nonlocal task
                if task is None:
                    task = progress.add_task("Processing...", total=total)
                progress.update(task, completed=current, description=f"[cyan]{name[:40]}[/cyan]")

            stats = await builder.process_folder(
                folder_id=folder_id,
                is_blog_folder=is_blog,
                progress_callback=progress_callback,
            )

        # Print summary
        console.print()
        table = Table(title="Genealogy Build Complete")
        table.add_column("Metric", style="cyan")
        table.add_column("Count", style="green")

        table.add_row("Images processed", str(stats.images_processed))
        table.add_row("Relationships created", str(stats.relationships_created))
        table.add_row("Sources resolved", str(stats.sources_resolved))
        table.add_row("Sources unresolved", str(stats.sources_unresolved))

        console.print(table)

        if stats.unresolved_filenames:
            console.print()
            console.print(f"[yellow]Unresolved sources ({len(stats.unresolved_filenames)}):[/yellow]")
            for filename in stats.unresolved_filenames[:10]:
                console.print(f"  [dim]- {filename}[/dim]")
            if len(stats.unresolved_filenames) > 10:
                console.print(f"  [dim]... and {len(stats.unresolved_filenames) - 10} more[/dim]")

    run_async(_build())


@genealogy_app.command("status")
def genealogy_status(
    db_path: Optional[Path] = typer.Option(None, "--db", help="Genealogy database path"),
):
    """Show genealogy statistics."""
    from .genealogy_db import get_genealogy_database

    db = get_genealogy_database(db_path)
    stats = db.get_stats()

    table = Table(title="Genealogy Status")
    table.add_column("Metric", style="cyan")
    table.add_column("Count", style="green")

    table.add_row("Total images", str(stats["total_images"]))
    table.add_row("Blog posts", str(stats["blog_posts"]))
    table.add_row("AI generated", str(stats["ai_generated"]))
    table.add_row("Total relationships", str(stats["total_relationships"]))
    table.add_row("Sibling groups", str(stats["sibling_groups"]))

    console.print(table)

    if stats["top_sources"]:
        console.print()
        source_table = Table(title="Top Source Images (Most Children)")
        source_table.add_column("Filename", style="cyan")
        source_table.add_column("Children", style="green")

        for source in stats["top_sources"][:5]:
            source_table.add_row(source["filename"][:50], str(source["children"]))

        console.print(source_table)


@genealogy_app.command("show")
def genealogy_show(
    filename: str = typer.Argument(..., help="Image filename to show genealogy for"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Genealogy database path"),
):
    """Show genealogy for a specific image."""
    from .genealogy_db import get_genealogy_database

    db = get_genealogy_database(db_path)
    image = db.get_image_by_filename(filename)

    if not image:
        console.print(f"[red]Image not found: {filename}[/red]")
        raise typer.Exit(1)

    console.print(f"\n[bold]{image.filename}[/bold]")
    console.print(f"  ID: {image.id}")
    console.print(f"  Eagle ID: {image.eagle_item_id or 'N/A'}")
    console.print(f"  Blog post: {'Yes' if image.is_blog_post else 'No'}")
    console.print(f"  AI generated: {'Yes' if image.is_ai_generated else 'No'}")

    # Get parents
    parents = db.get_parents(image.id)
    if parents:
        console.print(f"\n[cyan]Created from ({len(parents)} sources):[/cyan]")
        for parent in parents:
            console.print(f"  - {parent.filename}")

    # Get children
    children = db.get_children(image.id)
    if children:
        console.print(f"\n[cyan]Used to create ({len(children)} derivatives):[/cyan]")
        for child in children[:10]:
            console.print(f"  - {child.filename}")
        if len(children) > 10:
            console.print(f"  ... and {len(children) - 10} more")

    # Get siblings
    siblings = db.get_siblings(image.id)
    if siblings:
        console.print(f"\n[cyan]Siblings ({len(siblings)}):[/cyan]")
        for sibling in siblings[:5]:
            console.print(f"  - {sibling.filename}")
        if len(siblings) > 5:
            console.print(f"  ... and {len(siblings) - 5} more")

    # Summary
    counts = db.get_relationship_count(image.id)
    console.print(f"\n[dim]Total: {counts['parents']} parents, {counts['children']} children[/dim]")


@genealogy_app.command("export")
def genealogy_export(
    output: Path = typer.Argument(..., help="Output directory for JSON files"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Genealogy database path"),
    blog_only: bool = typer.Option(True, "--blog-only/--all", help="Export only blog posts and their ancestors"),
):
    """Export genealogy to JSON for blog integration."""
    from .genealogy_db import get_genealogy_database

    db = get_genealogy_database(db_path)

    # Create output directory
    output.mkdir(parents=True, exist_ok=True)

    console.print(f"[bold]Exporting genealogy to {output}...[/bold]")

    # Get images to export
    if blog_only:
        blog_posts = db.get_all_blog_posts()
        images_to_export = set()
        relationships_to_export = []

        # Include blog posts and all their ancestors
        for post in blog_posts:
            images_to_export.add(post.id)
            ancestors = db.get_all_ancestors(post.id)
            for ancestor in ancestors:
                images_to_export.add(ancestor.id)

        # Get all relevant images in batch
        logger = get_logger(__name__)
        logger.info(f"Fetching {len(images_to_export)} images in batch")
        all_images = db.get_images_by_ids(list(images_to_export))

        # Get relationships between these images
        with db._get_connection() as conn:
            placeholders = ",".join("?" * len(images_to_export))
            rows = conn.execute(f"""
                SELECT * FROM relationships
                WHERE parent_id IN ({placeholders})
                   OR child_id IN ({placeholders})
            """, list(images_to_export) + list(images_to_export)).fetchall()

            for row in rows:
                if row["parent_id"] in images_to_export and row["child_id"] in images_to_export:
                    relationships_to_export.append(dict(row))
    else:
        # Export everything in batch
        logger = get_logger(__name__)
        with db._get_connection() as conn:
            all_ids = [row["id"] for row in conn.execute("SELECT id FROM images").fetchall()]
            relationships_to_export = [
                dict(row)
                for row in conn.execute("SELECT * FROM relationships").fetchall()
            ]
        logger.info(f"Fetching {len(all_ids)} images in batch")
        all_images = db.get_images_by_ids(all_ids)

    # Export images.json
    images_data = [
        {
            "id": img.id,
            "filename": img.filename,
            "eagle_item_id": img.eagle_item_id,
            "is_blog_post": img.is_blog_post,
            "is_ai_generated": img.is_ai_generated,
        }
        for img in all_images if img
    ]

    with open(output / "images.json", "w", encoding="utf-8") as f:
        json.dump(images_data, f, indent=2)

    # Export relationships.json
    relationships_data = [
        {
            "parent_id": r["parent_id"],
            "child_id": r["child_id"],
            "workflow_hash": r.get("workflow_hash"),
        }
        for r in relationships_to_export
    ]

    with open(output / "relationships.json", "w", encoding="utf-8") as f:
        json.dump(relationships_data, f, indent=2)

    # Export a combined format for easier consumption
    # Build adjacency lists
    parents_map = {}  # child_id -> [parent_ids]
    children_map = {}  # parent_id -> [child_ids]

    for r in relationships_to_export:
        parent_id = r["parent_id"]
        child_id = r["child_id"]

        if child_id not in parents_map:
            parents_map[child_id] = []
        parents_map[child_id].append(parent_id)

        if parent_id not in children_map:
            children_map[parent_id] = []
        children_map[parent_id].append(child_id)

    # Create combined genealogy data
    genealogy_data = {}
    for img in all_images:
        if img:
            genealogy_data[img.id] = {
                "filename": img.filename,
                "eagle_item_id": img.eagle_item_id,
                "is_blog_post": img.is_blog_post,
                "is_ai_generated": img.is_ai_generated,
                "parents": parents_map.get(img.id, []),
                "children": children_map.get(img.id, []),
            }

    with open(output / "genealogy.json", "w", encoding="utf-8") as f:
        json.dump(genealogy_data, f, indent=2)

    # Print summary
    console.print()
    table = Table(title="Export Complete")
    table.add_column("File", style="cyan")
    table.add_column("Count", style="green")

    table.add_row("images.json", f"{len(images_data)} images")
    table.add_row("relationships.json", f"{len(relationships_data)} relationships")
    table.add_row("genealogy.json", "combined data")

    console.print(table)
    console.print(f"\n[dim]Files written to {output}[/dim]")


if __name__ == "__main__":
    app()
