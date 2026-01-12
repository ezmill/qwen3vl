# Phase 02-01 Summary: Error Handling Core

**Completed:** 2026-01-12
**Duration:** ~5 minutes

## One-liner

Try/except wrapping in genealogy.py and silent error handling in processor.py enables unattended overnight batch runs.

## Accomplishments

- Added module logger to genealogy.py using get_logger(__name__)
- Added `failed` counter field to GenealogyStats dataclass
- Wrapped process_item call in try/except to prevent batch crashes
- Added info-level logging at start/end of process_folder
- Added debug logging to extract_prompt_from_png for troubleshooting
- Removed console.print error output from processor.py (errors go to log only)
- Added logger.error with exc_info=True to sync_to_eagle for full tracebacks

## Files Modified

| File | Change |
|------|--------|
| `qwen_tagger/genealogy.py` | Modified - added error handling, logging, and failed counter |
| `qwen_tagger/processor.py` | Modified - removed console error output, added silent logging |

## Task Commits

| Task | Commit | Description |
|------|--------|-------------|
| Task 1 | `ce7c417` | feat(02-01): add error handling and logging to genealogy.py |
| Task 2 | `aea2d4f` | feat(02-01): make processor.py error handling silent |

## Verification Results

- [x] `python -c "from qwen_tagger.genealogy import GenealogyStats; print(hasattr(GenealogyStats, 'failed'))"` returns True
- [x] `grep -c "console.print.*Error" qwen_tagger/processor.py` returns 0
- [x] `grep -c "logger.error" qwen_tagger/genealogy.py` returns at least 1
- [x] `grep -c "except Exception" qwen_tagger/genealogy.py` returns at least 1

## Deviations

None. All tasks completed as specified in the plan.

## Notes

- Error handling follows the "never crash the batch" principle
- All errors logged with full traceback (exc_info=True) for morning diagnosis
- Console remains clean for Rich progress display during batch runs
- GenealogyStats.failed tracks count for post-run analysis
