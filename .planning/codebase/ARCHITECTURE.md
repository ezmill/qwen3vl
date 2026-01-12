# Architecture

**Analysis Date:** 2026-01-12

## Pattern Overview

**Overall:** Modular Layered CLI Application with Async I/O

**Key Characteristics:**
- Single CLI executable with subcommands
- Async-first design for concurrent API calls
- Dual SQLite database system (processing + genealogy)
- Two-phase processing (local first, then sync to Eagle)

## Layers

**Presentation Layer (CLI):**
- Purpose: Parse user input, format output, handle progress
- Contains: Typer commands, Rich console formatting
- Location: `qwen_tagger/cli.py`
- Depends on: Service layer for business logic
- Used by: User via `qwen-tagger` command

**Service/Business Logic Layer:**
- Purpose: Core processing orchestration
- Contains: `Processor`, `GenealogyBuilder`
- Location: `qwen_tagger/processor.py`, `qwen_tagger/genealogy.py`
- Depends on: Client layer, Data layer
- Used by: CLI commands

**Client Integration Layer:**
- Purpose: External service communication
- Contains: `EagleClient`, `OllamaClient`, `WikidataClient`
- Location: `qwen_tagger/eagle_client.py`, `qwen_tagger/ollama_client.py`, `qwen_tagger/wikidata.py`
- Depends on: httpx, ollama library
- Used by: Service layer

**Data Layer:**
- Purpose: Persistence and data models
- Contains: `Database`, `GenealogyDatabase`, Pydantic models
- Location: `qwen_tagger/database.py`, `qwen_tagger/genealogy_db.py`
- Depends on: sqlite3, Pydantic
- Used by: Service layer

**Utility Layer:**
- Purpose: Shared helpers and metadata extraction
- Contains: Signatures, ComfyUI metadata parser
- Location: `qwen_tagger/utils/`, `qwen_tagger/comfy_metadata.py`
- Depends on: Pillow, json
- Used by: Service layer

## Data Flow

**Image Tagging Flow:**

1. User runs: `qwen-tagger process --folder-id X --profile reference`
2. CLI creates Processor with config
3. Processor connects to Eagle, gets folder items
4. For each NEW or CHANGED item (content signature check):
   - Download image from Eagle library path
   - Extract ComfyUI metadata if present
   - Load prompt template (reference_tags.txt or work_tags.txt)
   - Encode image to base64
   - Call Ollama (Qwen3-VL) for analysis
   - Parse response to tags
   - Store result in qwen_tagger.db (not synced)
5. User runs: `qwen-tagger sync`
6. Processor gets unsynced results, updates Eagle items

**Genealogy Build Flow:**

1. User runs: `qwen-tagger genealogy build --folder-id X`
2. CLI creates GenealogyBuilder
3. Builder builds filename index (Eagle items + ComfyUI input dir)
4. For each item with PNG metadata:
   - Extract ComfyUI prompt JSON
   - Find LoadImage nodes (source references)
   - Resolve filenames to Eagle item IDs
   - Create ImageNode and Relationship records
5. Stats returned (relationships created, unresolved sources)

**State Management:**
- File-based: All state in `.db` files and Eagle library
- No persistent in-memory state
- Each command execution is independent

## Key Abstractions

**Processor:**
- Purpose: Orchestrate tagging workflow
- Location: `qwen_tagger/processor.py`
- Pattern: Stateful service with async methods
- Methods: `process_folder()`, `sync_to_eagle()`, `_process_item()`

**GenealogyBuilder:**
- Purpose: Build image relationship graphs
- Location: `qwen_tagger/genealogy.py`
- Pattern: Stateful service with async methods
- Methods: `build_filename_index()`, `process_item()`, `process_folder()`

**Database:**
- Purpose: SQLite wrapper with Pydantic models
- Location: `qwen_tagger/database.py`
- Pattern: Repository pattern with context managers
- Methods: `upsert_item()`, `get_pending_items()`, `add_result()`

**Clients:**
- Purpose: Thin HTTP wrappers for external services
- Location: `qwen_tagger/*_client.py`
- Pattern: Async client with connection checking
- Examples: `EagleClient`, `OllamaClient`

## Entry Points

**CLI Entry:**
- Location: `qwen_tagger/cli.py`
- Triggers: User runs `qwen-tagger <command>`
- Responsibilities: Parse args, create services, format output
- Entry point defined: `pyproject.toml` → `qwen-tagger = "qwen_tagger.cli:app"`

**Main Commands:**
- `process` - Process images with AI tagging
- `sync` - Push tags to Eagle
- `genealogy build` - Build image relationships
- `genealogy export` - Export genealogy data

## Error Handling

**Strategy:** Broad exception handling with console output

**Patterns:**
- try/catch at service boundaries
- Errors printed via Rich console
- Some silent failures (except: pass) for non-critical operations

## Cross-Cutting Concerns

**Logging:**
- Console output via Rich (no structured logging)
- Print statements for debug info

**Validation:**
- Pydantic models for API responses and database records
- CLI validation via Typer

**Configuration:**
- Centralized in `qwen_tagger/config.py`
- Pydantic model with Field defaults

---

*Architecture analysis: 2026-01-12*
*Update when major patterns change*
