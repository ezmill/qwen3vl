# Coding Conventions

**Analysis Date:** 2026-01-12

## Naming Patterns

**Files:**
- `snake_case.py` for all modules (e.g., `eagle_client.py`, `comfy_metadata.py`)
- `test_*.py` for test files (e.g., `test_ollama.py`)
- Package directory: `snake_case` (e.g., `qwen_tagger/`)
- CLI command: `kebab-case` (e.g., `qwen-tagger`)

**Functions:**
- `snake_case` for all functions (e.g., `process_folder()`, `extract_comfy_metadata()`)
- Private methods prefixed with underscore (e.g., `_encode_image()`, `_init_db()`)
- Async methods: `async def` prefix, no special naming

**Variables:**
- `snake_case` for variables (e.g., `folder_id`, `content_signature`)
- `UPPER_SNAKE_CASE` for constants (e.g., `BASE_URL`, `MODEL_PATTERNS`)
- No underscore prefix for private instance variables

**Types:**
- `PascalCase` for classes (e.g., `EagleClient`, `Processor`)
- `PascalCase` for Pydantic models (e.g., `ItemRecord`, `EagleItem`)
- `*Client` suffix for external service clients
- `*Record` suffix for database records
- `*Info` suffix for data containers

## Code Style

**Formatting:**
- 4-space indentation (Python standard)
- No explicit line length limit enforced
- Double quotes for strings
- No semicolons

**Linting:**
- No automated linting configured
- Manual PEP 8 compliance
- Type hints throughout

## Import Organization

**Order:**
1. Standard library imports (`asyncio`, `json`, `pathlib`)
2. Third-party imports (`typer`, `rich`, `httpx`)
3. Local imports (`.config`, `.database`)

**Grouping:**
- Blank line between groups
- Alphabetical within groups

**Path Aliases:**
- None configured
- Relative imports used (`.config`, `.database`)

## Error Handling

**Patterns:**
- Try/catch at service boundaries
- Broad `except Exception` in some non-critical paths
- Errors printed via Rich console

**Error Types:**
- Throw on invalid input, missing dependencies
- Silent failures for optional metadata extraction
- No custom exception classes

## Logging

**Framework:**
- Console output via Rich (`qwen_tagger/cli.py`)
- Print statements for debug info
- No structured logging

**Patterns:**
- `console.print()` for user-facing output
- `print(flush=True)` in test files
- No log levels or structured format

## Comments

**When to Comment:**
- Explain "why" not "what"
- Document business rules and edge cases
- Section separators in large files (`# ---`)

**JSDoc/TSDoc:**
- Google-style docstrings with Args, Returns sections
- Module docstrings at file top
- Class docstrings after class definition

**TODO Comments:**
- Format: `# TODO:` or inline in code
- No linked issues

## Function Design

**Size:**
- Most functions under 50 lines
- Complex functions extracted to helpers

**Parameters:**
- Max 3-4 direct parameters
- Options objects for complex configs (`ProcessingOptions`)
- Destructuring via Pydantic models

**Return Values:**
- Explicit return statements
- `Optional[]` for nullable returns
- Dict for multi-value returns

## Module Design

**Exports:**
- No barrel files (direct imports)
- Named exports only
- Factory functions (`get_database()`, `create_processor()`)

**Barrel Files:**
- Not used (no `__all__` exports)
- Direct imports from modules

---

*Convention analysis: 2026-01-12*
*Update when patterns change*
