"""CLI interface for qwen-tagger."""

import asyncio
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from .config import Config, ProcessingOptions, get_default_config
from .database import get_database
from .eagle_client import get_eagle_client
from .ollama_client import get_ollama_client
from .processor import create_processor

app = typer.Typer(
    name="qwen-tagger",
    help="Batch image captioning/tagging with Qwen3-VL via Ollama, integrated with Eagle",
    no_args_is_help=True
)

console = Console()


def run_async(coro):
    """Helper to run async functions."""
    return asyncio.get_event_loop().run_until_complete(coro)


@app.command()
def process(
    folder_id: str = typer.Option(..., "--folder-id", "-f", help="Eagle folder ID to process"),
    profile: str = typer.Option("reference", "--profile", "-p", help="Tagging profile: 'reference' or 'work'"),
    tags: bool = typer.Option(True, "--tags/--no-tags", help="Generate tags"),
    caption: bool = typer.Option(False, "--caption/--no-caption", help="Generate captions"),
    limit: int = typer.Option(0, "--limit", "-l", help="Limit number of items (0 = no limit)"),
    skip_existing: bool = typer.Option(True, "--skip-existing/--reprocess", help="Skip already processed items"),
    db_path: Optional[Path] = typer.Option(None, "--db", help="Database path")
):
    """Process images in an Eagle folder with AI tagging."""

    if profile not in ("reference", "work"):
        console.print(f"[red]Invalid profile: {profile}. Use 'reference' or 'work'[/red]")
        raise typer.Exit(1)

    config = get_default_config()
    if db_path:
        config.database_path = db_path

    options = ProcessingOptions(
        folder_id=folder_id,
        profile=profile,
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

        stats = await processor.process_folder(options)

        # Print summary
        console.print()
        table = Table(title="Processing Complete")
        table.add_column("Metric", style="cyan")
        table.add_column("Count", style="green")

        table.add_row("Total items", str(stats["total"]))
        table.add_row("Processed", str(stats["processed"]))
        table.add_row("Skipped (unchanged)", str(stats["skipped"]))
        table.add_row("Failed", str(stats["failed"]))

        console.print(table)

        if stats["processed"] > 0:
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


if __name__ == "__main__":
    app()
