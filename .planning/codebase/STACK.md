# Technology Stack

**Analysis Date:** 2026-01-12

## Languages

**Primary:**
- Python 3.10+ - All application code

**Secondary:**
- None (single language codebase)

## Runtime

**Environment:**
- Python 3.10+ (required)
- Ollama - Local LLM inference engine (qwen3-vl:8b model)

**Package Manager:**
- pip with setuptools
- hatchling build backend - `pyproject.toml`
- No lockfile present

## Frameworks

**Core:**
- Typer 0.12.0+ - CLI framework (`qwen_tagger/cli.py`)
- Pydantic 2.0.0+ - Data validation and models (throughout)

**Testing:**
- Manual test scripts (no pytest/unittest configuration)

**Build/Dev:**
- hatchling - Build backend
- pip editable installs (`pip install -e .`)

## Key Dependencies

**Critical:**
- ollama 0.4.0+ - Vision model inference (`qwen_tagger/ollama_client.py`)
- httpx 0.27.0+ - Async HTTP client for Eagle API and Wikidata (`qwen_tagger/eagle_client.py`, `qwen_tagger/wikidata.py`)
- Pillow 10.0.0+ - Image processing and encoding (`qwen_tagger/ollama_client.py`)
- Rich 13.0.0+ - Terminal UI and progress bars (`qwen_tagger/cli.py`)

**Infrastructure:**
- sqlite3 (stdlib) - Local database storage
- Playwright - Browser automation for reverse image search (`qwen_tagger/google_search.py`)

## Configuration

**Environment:**
- No .env files used
- Configuration via Python config class (`qwen_tagger/config.py`)
- Hardcoded defaults: Ollama at `http://localhost:11434`, Eagle at `http://localhost:41595`

**Build:**
- `pyproject.toml` - Project metadata and dependencies

## Platform Requirements

**Development:**
- Windows (primary development platform)
- Requires Ollama running with `qwen3-vl:8b` model
- Requires Eagle app running (for tag syncing)

**Production:**
- Distributed as pip package
- Installed via `pip install -e .`
- CLI entry point: `qwen-tagger`

---

*Stack analysis: 2026-01-12*
*Update after major dependency changes*
