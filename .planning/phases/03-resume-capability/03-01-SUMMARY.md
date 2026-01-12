# Summary: 03-01 Progress Tracking Schema

**One-liner**: Added BatchRun model and database table to track batch processing state for resume capability

## Commits

- `eb679b7` feat(03-01): add BatchRun model and table
- `b471ec9` feat(03-01): add batch run CRUD methods
- `90a3d05` feat(03-01): integrate batch tracking into processor

## What Changed

### BatchRun Model (database.py)
New Pydantic model tracking:
- `eagle_folder_id`, `folder_name`, `profile` - identify the batch
- `total_items`, `processed_count`, `skipped_count`, `failed_count` - progress tracking
- `status` - running/completed/interrupted for resume detection
- `started_at`, `completed_at` - timing

### Database Schema (database.py)
Added `batch_runs` table with:
- All BatchRun fields persisted
- Index on status field for efficient incomplete batch lookup

### CRUD Methods (database.py)
- `start_batch_run()` - creates new batch with running status
- `update_batch_progress()` - updates counts during processing
- `complete_batch_run()` - marks batch finished with timestamp
- `get_incomplete_batch()` - finds most recent incomplete batch for resume

### Processor Integration (processor.py)
- `process_folder()` now starts a batch run after getting items
- Progress updated every 10 items (efficient DB writes)
- Batch marked completed at end of processing
- Interrupted batches stay in 'running' status for later resume

## Files Modified

- `qwen_tagger/database.py` - BatchRun model, table schema, CRUD methods
- `qwen_tagger/processor.py` - batch tracking integration

## Verification

All checks passed:
- [x] BatchRun model imports successfully
- [x] batch_runs table created in database
- [x] All CRUD methods exist and work correctly
- [x] Processor creates and completes batch runs

## Notes

The foundation for resume capability is now in place. Interrupted runs will have batch records with status='running' that can be detected and resumed in 03-02.
