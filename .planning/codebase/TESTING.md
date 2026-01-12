# Testing Patterns

**Analysis Date:** 2026-01-12

## Test Framework

**Runner:**
- Manual test scripts (no pytest/unittest configuration)
- Direct Python execution (`python test_*.py`)

**Assertion Library:**
- Print-based verification (no assertions)
- Manual inspection of output

**Run Commands:**
```bash
python test_ollama.py              # Smoke test clients
python test_process.py             # Full workflow test
python test_path.py                # Simple test
```

## Test File Organization

**Location:**
- Root directory (not organized in `tests/`)
- Files: `test_ollama.py`, `test_process.py`, `test_path.py`

**Naming:**
- `test_*.py` prefix for all test files
- No distinction between unit/integration in filename

**Structure:**
```
qwen3vl/
├── test_ollama.py      # Client connectivity tests
├── test_process.py     # Full workflow tests
├── test_path.py        # Simple tests
└── qwen_tagger/        # Source code (no co-located tests)
```

## Test Structure

**Suite Organization:**
```python
import asyncio
from qwen_tagger.ollama_client import OllamaClient

async def test():
    """Manual test function - print-based verification."""
    client = OllamaClient()

    # Test connection
    connected = await client.check_connection()
    print(f"Connected: {connected}")

    # Test functionality
    result = await client.some_method()
    print(f"Result: {result}")

if __name__ == "__main__":
    asyncio.run(test())
```

**Patterns:**
- `async def test()` main function
- `asyncio.run()` for execution
- Print statements for output
- No setup/teardown hooks

## Mocking

**Framework:**
- Not used (tests use real services)

**Patterns:**
- Tests require real Eagle and Ollama running
- No mocking of external dependencies

**What to Mock (recommended):**
- Eagle API responses
- Ollama model responses
- File system operations

## Fixtures and Factories

**Test Data:**
- Hardcoded folder IDs in test files
- No factory functions
- No fixture files

**Location:**
- Inline in test files

## Coverage

**Requirements:**
- No coverage target
- No coverage measurement

**Configuration:**
- Not configured

## Test Types

**Unit Tests:**
- Not present
- No isolated function tests

**Integration Tests:**
- `test_process.py` - Full workflow (Eagle → Database → Processor)
- `test_ollama.py` - Client connectivity

**E2E Tests:**
- Not automated
- Manual CLI testing per README examples

## Common Patterns

**Async Testing:**
```python
async def test():
    result = await async_function()
    print(f"Result: {result}")

asyncio.run(test())
```

**Error Testing:**
- Not implemented
- No explicit error case tests

**Validation Scripts:**
- `check_eagle_count.py` - Pagination validation
- `check_genealogy.py` - Genealogy data verification
- `rebuild_genealogy.py` - Database rebuild utility

## Test Gaps

**Untested Areas:**
- `qwen_tagger/utils/signatures.py` - Content signature logic
- `qwen_tagger/comfy_metadata.py` - Metadata extraction
- `qwen_tagger/genealogy.py` - Graph traversal
- CLI commands - No automated tests
- Error handling paths
- Edge cases

**Recommended Tests:**
1. Unit tests for `extract_source_images_from_prompt()`
2. Unit tests for `create_content_signature()`
3. Integration tests with mocked Eagle/Ollama
4. CLI command tests with Typer test client
5. Error case tests for invalid inputs

---

*Testing analysis: 2026-01-12*
*Update when test patterns change*
