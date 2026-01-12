# Codebase Concerns

**Analysis Date:** 2026-01-12

## Tech Debt

**Hardcoded User Path:**
- Issue: Windows-specific path hardcoded in genealogy build
- File: `qwen_tagger/cli.py` (line 548)
- Why: Quick implementation during development
- Impact: Won't work on other machines, not portable
- Fix approach: Move to config or make optional with environment variable

**Incomplete Export Function:**
- Issue: Dead code in export_results when no folder_id provided
- File: `qwen_tagger/cli.py` (lines 378-386)
- Why: Partially implemented feature
- Impact: Export without folder_id returns empty data
- Fix approach: Implement `get_all_items()` method in database

**Broad Exception Handling:**
- Issue: Multiple `except Exception: pass` blocks
- Files: `qwen_tagger/wikidata.py`, `qwen_tagger/genealogy.py`, `qwen_tagger/google_search.py`, `qwen_tagger/comfy_metadata.py`
- Why: Quick error suppression during development
- Impact: Silent failures, hard to debug
- Fix approach: Log errors, use specific exception types

## Known Bugs

**Silent Metadata Failures:**
- Symptoms: Some images processed without metadata extraction
- Trigger: Malformed PNG metadata
- Workaround: None (failures are silent)
- Root cause: Broad exception handling in `extract_comfy_metadata()`
- File: `qwen_tagger/comfy_metadata.py` (line 125)

## Security Considerations

**No Input Validation:**
- Risk: Invalid folder_id passed to commands without validation
- Files: `qwen_tagger/cli.py` (throughout)
- Current mitigation: None
- Recommendations: Validate folder exists before processing

**No Rate Limiting:**
- Risk: Wikidata/Yandex could rate-limit requests
- Files: `qwen_tagger/wikidata.py`, `qwen_tagger/google_search.py`
- Current mitigation: None
- Recommendations: Add exponential backoff

## Performance Bottlenecks

**N+1 Query in Genealogy Export:**
- Problem: Individual query per image in export loop
- File: `qwen_tagger/cli.py` (lines 731-734)
- Measurement: Not profiled
- Cause: `get_image_by_id()` called in loop
- Improvement path: Add batch fetch method `get_images_by_ids()`

**Recursive Ancestor Traversal:**
- Problem: Recursive query per blog post for ancestors
- File: `qwen_tagger/cli.py` (lines 722-727)
- Measurement: Not profiled
- Cause: `get_all_ancestors()` called per post
- Improvement path: Iterative approach or caching

## Fragile Areas

**ComfyUI Metadata Parsing:**
- File: `qwen_tagger/genealogy.py` (lines 59-217)
- Why fragile: Complex graph traversal logic with minimal documentation
- Common failures: Unhandled node types, malformed JSON
- Safe modification: Add tests before changing
- Test coverage: None

**Response Parsing:**
- File: `qwen_tagger/ollama_client.py` (lines 121-177)
- Why fragile: Assumes specific LLM response format
- Common failures: Format changes silently discard data
- Safe modification: Add logging for unparsed responses
- Test coverage: None

## Scaling Limits

**SQLite Database:**
- Current capacity: Suitable for personal use (thousands of images)
- Limit: Performance degrades with millions of records
- Symptoms at limit: Slow queries, lock contention
- Scaling path: Add indexes, consider PostgreSQL for large scale

## Dependencies at Risk

**Playwright:**
- Risk: Browser automation can break with Chromium updates
- Impact: Reverse image search fails
- Migration plan: Consider API-based alternatives

## Missing Critical Features

**No Logging Framework:**
- Problem: All output via print/console
- Current workaround: Manual output inspection
- Blocks: Production debugging, error tracking
- Implementation complexity: Low (add logging module)

**No Configuration File:**
- Problem: All settings hardcoded or in Python
- Current workaround: Edit source code
- Blocks: Easy deployment customization
- Implementation complexity: Low (add .env or config.yaml)

## Test Coverage Gaps

**Genealogy Graph Traversal:**
- What's not tested: `extract_source_images_from_prompt()`, `get_connected_nodes()`
- Risk: Graph parsing bugs go unnoticed
- Priority: High
- Difficulty to test: Medium (need ComfyUI metadata fixtures)

**Error Handling Paths:**
- What's not tested: All exception handlers
- Risk: Failures may not be handled gracefully
- Priority: Medium
- Difficulty to test: Low (mock failures)

**CLI Commands:**
- What's not tested: All Typer commands
- Risk: Regressions in user interface
- Priority: Medium
- Difficulty to test: Low (Typer test client available)

---

*Concerns audit: 2026-01-12*
*Update as issues are fixed or new ones discovered*
