# Codebase Structure

**Analysis Date:** 2026-01-12

## Directory Layout

```
qwen3vl/
├── qwen_tagger/           # Main package (14 Python files)
│   ├── __init__.py        # Package metadata (v0.1.0)
│   ├── cli.py             # CLI commands (30KB, ~836 lines)
│   ├── config.py          # Configuration management
│   ├── database.py        # Qwen-tagger SQLite database
│   ├── genealogy_db.py    # Genealogy SQLite database
│   ├── genealogy.py       # Genealogy builder logic
│   ├── processor.py       # Main processing orchestrator
│   ├── eagle_client.py    # Eagle API client
│   ├── ollama_client.py   # Ollama LLM client
│   ├── comfy_metadata.py  # ComfyUI PNG metadata extraction
│   ├── wikidata.py        # Wikidata enrichment
│   ├── google_search.py   # Reverse image search
│   └── utils/             # Utility modules
│       ├── __init__.py
│       └── signatures.py  # Content change detection
├── prompts/               # AI prompt templates
│   ├── reference_tags.txt # Art reference tagging prompt
│   └── work_tags.txt      # Generated image tagging prompt
├── discovery/             # Analysis scripts and reports
│   └── DISCOVERY_REPORT.md
├── .planning/             # Project planning (GSD)
│   └── codebase/          # Codebase documentation
├── pyproject.toml         # Project configuration
├── README.md              # User documentation
├── SPEC.md                # Feature specification
├── qwen_tagger.db         # Processing database (generated)
├── genealogy.db           # Genealogy database (generated)
└── [debug scripts]        # Root-level validation scripts
```

## Directory Purposes

**qwen_tagger/**
- Purpose: Main Python package
- Contains: All application code
- Key files: `cli.py` (entry), `processor.py` (orchestration), `database.py` (persistence)
- Subdirectories: `utils/` for helpers

**prompts/**
- Purpose: AI prompt templates
- Contains: `.txt` files with prompt templates
- Key files: `reference_tags.txt`, `work_tags.txt`

**discovery/**
- Purpose: Research and analysis documentation
- Contains: Markdown reports from metadata analysis
- Key files: `DISCOVERY_REPORT.md`

**.planning/**
- Purpose: GSD project planning
- Contains: Codebase documentation
- Subdirectories: `codebase/` for stack/architecture docs

## Key File Locations

**Entry Points:**
- `qwen_tagger/cli.py` - CLI entry point (Typer app)
- CLI command: `qwen-tagger`

**Configuration:**
- `pyproject.toml` - Project metadata, dependencies, entry point
- `qwen_tagger/config.py` - Runtime configuration

**Core Logic:**
- `qwen_tagger/processor.py` - Main processing workflow
- `qwen_tagger/genealogy.py` - Genealogy building logic
- `qwen_tagger/comfy_metadata.py` - Metadata extraction

**Data Layer:**
- `qwen_tagger/database.py` - Processing database operations
- `qwen_tagger/genealogy_db.py` - Genealogy database operations

**External Clients:**
- `qwen_tagger/eagle_client.py` - Eagle API integration
- `qwen_tagger/ollama_client.py` - Ollama LLM integration
- `qwen_tagger/wikidata.py` - Wikidata enrichment
- `qwen_tagger/google_search.py` - Reverse image search

**Testing:**
- `test_ollama.py` - Ollama client smoke test
- `test_process.py` - Full workflow test
- `test_path.py` - Simple path test

**Documentation:**
- `README.md` - User-facing usage guide
- `SPEC.md` - Feature specification for genealogy

## Naming Conventions

**Files:**
- `snake_case.py` - All Python modules
- `test_*.py` - Test files (at root)
- `*.txt` - Prompt templates
- `*.md` - Documentation

**Directories:**
- `snake_case` - All directories
- Singular for packages (`qwen_tagger/`)
- Plural for collections (`prompts/`)

**Special Patterns:**
- `*_client.py` - External service clients
- `*_db.py` - Database modules
- `__init__.py` - Package markers

## Where to Add New Code

**New CLI Command:**
- Primary code: `qwen_tagger/cli.py` (add new `@app.command()`)
- Tests: Create `test_<command>.py` at root

**New External Service:**
- Implementation: `qwen_tagger/<service>_client.py`
- Types: Add Pydantic models in same file
- Tests: `test_<service>.py` at root

**New Feature:**
- Primary code: New file in `qwen_tagger/` or extend existing
- Database: Add schema to `database.py` or `genealogy_db.py`
- CLI: Add command in `cli.py`

**New Prompt Template:**
- Implementation: `prompts/<profile>_tags.txt`
- Config: Update `qwen_tagger/config.py` if needed

**Utilities:**
- Shared helpers: `qwen_tagger/utils/`
- Type definitions: In relevant module files

## Special Directories

**qwen_tagger/__pycache__/**
- Purpose: Python bytecode cache
- Source: Auto-generated
- Committed: No (.gitignore)

**Generated Files:**
- `qwen_tagger.db` - Processing database (runtime)
- `genealogy.db` - Genealogy database (runtime)
- `.venv/` - Virtual environment (runtime)

---

*Structure analysis: 2026-01-12*
*Update when directory structure changes*
