"""SQLite database for tracking processed items and results."""

import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Optional
from contextlib import contextmanager
from pydantic import BaseModel


class ItemRecord(BaseModel):
    """Database record for a processed item."""
    id: Optional[int] = None
    eagle_item_id: str
    eagle_folder_id: str
    file_path: str
    file_name: str
    content_signature: str
    status: str = "pending"
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None
    processed_at: Optional[datetime] = None


class ResultRecord(BaseModel):
    """Database record for a processing result."""
    id: Optional[int] = None
    item_id: int
    prompt_type: str  # 'caption' or 'tags'
    prompt_text: str
    response: str
    model: str
    synced_to_eagle: bool = False
    created_at: Optional[datetime] = None


class FailureRecord(BaseModel):
    """Database record for a processing failure."""
    id: Optional[int] = None
    eagle_item_id: str
    file_name: str
    error_type: str  # Exception class name
    error_message: str
    traceback: Optional[str] = None
    operation: str  # "process", "sync", "genealogy"
    created_at: Optional[datetime] = None


class BatchRun(BaseModel):
    """Database record for a batch processing run."""
    id: Optional[int] = None
    eagle_folder_id: str
    folder_name: str
    profile: str
    total_items: int
    processed_count: int = 0
    skipped_count: int = 0
    failed_count: int = 0
    status: str = "running"  # running, completed, interrupted
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


SCHEMA = """
-- Track processed items with content signatures
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    eagle_item_id TEXT UNIQUE NOT NULL,
    eagle_folder_id TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_name TEXT NOT NULL,
    content_signature TEXT NOT NULL,
    status TEXT DEFAULT 'pending',
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    processed_at TIMESTAMP
);

-- Store generated results
CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL,
    prompt_type TEXT NOT NULL,
    prompt_text TEXT NOT NULL,
    response TEXT NOT NULL,
    model TEXT NOT NULL,
    synced_to_eagle BOOLEAN DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

-- Track folder processing state
CREATE TABLE IF NOT EXISTS folders (
    id INTEGER PRIMARY KEY,
    eagle_folder_id TEXT UNIQUE NOT NULL,
    folder_name TEXT NOT NULL,
    parent_eagle_id TEXT,
    content_signature TEXT,
    last_processed TIMESTAMP
);

-- Track processing failures for post-run analysis
CREATE TABLE IF NOT EXISTS failures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    eagle_item_id TEXT NOT NULL,
    file_name TEXT NOT NULL,
    error_type TEXT NOT NULL,
    error_message TEXT NOT NULL,
    traceback TEXT,
    operation TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Track batch processing runs for resume capability
CREATE TABLE IF NOT EXISTS batch_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    eagle_folder_id TEXT NOT NULL,
    folder_name TEXT NOT NULL,
    profile TEXT NOT NULL,
    total_items INTEGER NOT NULL,
    processed_count INTEGER DEFAULT 0,
    skipped_count INTEGER DEFAULT 0,
    failed_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'running',
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_items_status ON items(status);
CREATE INDEX IF NOT EXISTS idx_items_eagle_id ON items(eagle_item_id);
CREATE INDEX IF NOT EXISTS idx_items_folder ON items(eagle_folder_id);
CREATE INDEX IF NOT EXISTS idx_results_item ON results(item_id);
CREATE INDEX IF NOT EXISTS idx_results_synced ON results(synced_to_eagle);
CREATE INDEX IF NOT EXISTS idx_failures_operation ON failures(operation);
CREATE INDEX IF NOT EXISTS idx_batch_runs_status ON batch_runs(status);
"""


class Database:
    """SQLite database manager for qwen-tagger."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """Initialize the database schema."""
        with self._get_connection() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _get_connection(self):
        """Get a database connection with WAL mode for better performance."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # Item operations

    def get_item_by_eagle_id(self, eagle_item_id: str) -> Optional[ItemRecord]:
        """Get an item record by Eagle item ID."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM items WHERE eagle_item_id = ?",
                (eagle_item_id,)
            ).fetchone()
            if row:
                return ItemRecord(**dict(row))
            return None

    def upsert_item(self, item: ItemRecord) -> int:
        """Insert or update an item record. Returns the item ID."""
        with self._get_connection() as conn:
            existing = conn.execute(
                "SELECT id FROM items WHERE eagle_item_id = ?",
                (item.eagle_item_id,)
            ).fetchone()

            if existing:
                conn.execute("""
                    UPDATE items SET
                        eagle_folder_id = ?,
                        file_path = ?,
                        file_name = ?,
                        content_signature = ?,
                        status = ?,
                        error_message = ?,
                        processed_at = ?
                    WHERE eagle_item_id = ?
                """, (
                    item.eagle_folder_id,
                    item.file_path,
                    item.file_name,
                    item.content_signature,
                    item.status,
                    item.error_message,
                    item.processed_at,
                    item.eagle_item_id
                ))
                return existing["id"]
            else:
                cursor = conn.execute("""
                    INSERT INTO items (
                        eagle_item_id, eagle_folder_id, file_path, file_name,
                        content_signature, status, error_message
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    item.eagle_item_id,
                    item.eagle_folder_id,
                    item.file_path,
                    item.file_name,
                    item.content_signature,
                    item.status,
                    item.error_message
                ))
                return cursor.lastrowid

    def update_item_status(self, eagle_item_id: str, status: str, error_message: str = None):
        """Update the status of an item."""
        with self._get_connection() as conn:
            processed_at = datetime.now().isoformat() if status == "completed" else None
            conn.execute("""
                UPDATE items SET status = ?, error_message = ?, processed_at = ?
                WHERE eagle_item_id = ?
            """, (status, error_message, processed_at, eagle_item_id))

    def get_pending_items(self, folder_id: Optional[str] = None) -> list[ItemRecord]:
        """Get all pending items, optionally filtered by folder."""
        with self._get_connection() as conn:
            if folder_id:
                rows = conn.execute(
                    "SELECT * FROM items WHERE status = 'pending' AND eagle_folder_id = ?",
                    (folder_id,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM items WHERE status = 'pending'"
                ).fetchall()
            return [ItemRecord(**dict(row)) for row in rows]

    def get_items_by_folder(self, folder_id: str) -> list[ItemRecord]:
        """Get all items in a folder."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM items WHERE eagle_folder_id = ?",
                (folder_id,)
            ).fetchall()
            return [ItemRecord(**dict(row)) for row in rows]

    def check_signature_changed(self, eagle_item_id: str, new_signature: str) -> bool:
        """Check if an item's content signature has changed."""
        existing = self.get_item_by_eagle_id(eagle_item_id)
        if not existing:
            return True  # New item
        return existing.content_signature != new_signature

    # Result operations

    def add_result(self, result: ResultRecord) -> int:
        """Add a new result. Returns the result ID."""
        with self._get_connection() as conn:
            cursor = conn.execute("""
                INSERT INTO results (
                    item_id, prompt_type, prompt_text, response, model, synced_to_eagle
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                result.item_id,
                result.prompt_type,
                result.prompt_text,
                result.response,
                result.model,
                result.synced_to_eagle
            ))
            return cursor.lastrowid

    def get_results_for_item(self, item_id: int) -> list[ResultRecord]:
        """Get all results for an item."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM results WHERE item_id = ?",
                (item_id,)
            ).fetchall()
            return [ResultRecord(**dict(row)) for row in rows]

    def get_unsynced_results(self, folder_id: Optional[str] = None) -> list[tuple[ItemRecord, ResultRecord]]:
        """Get all results not yet synced to Eagle."""
        with self._get_connection() as conn:
            if folder_id:
                rows = conn.execute("""
                    SELECT i.*, r.id as result_id, r.item_id, r.prompt_type,
                           r.prompt_text, r.response, r.model, r.synced_to_eagle,
                           r.created_at as result_created_at
                    FROM results r
                    JOIN items i ON r.item_id = i.id
                    WHERE r.synced_to_eagle = 0 AND i.eagle_folder_id = ?
                """, (folder_id,)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT i.*, r.id as result_id, r.item_id, r.prompt_type,
                           r.prompt_text, r.response, r.model, r.synced_to_eagle,
                           r.created_at as result_created_at
                    FROM results r
                    JOIN items i ON r.item_id = i.id
                    WHERE r.synced_to_eagle = 0
                """).fetchall()

            results = []
            for row in rows:
                row_dict = dict(row)
                item = ItemRecord(
                    id=row_dict["id"],
                    eagle_item_id=row_dict["eagle_item_id"],
                    eagle_folder_id=row_dict["eagle_folder_id"],
                    file_path=row_dict["file_path"],
                    file_name=row_dict["file_name"],
                    content_signature=row_dict["content_signature"],
                    status=row_dict["status"],
                    error_message=row_dict["error_message"],
                    created_at=row_dict["created_at"],
                    processed_at=row_dict["processed_at"]
                )
                result = ResultRecord(
                    id=row_dict["result_id"],
                    item_id=row_dict["item_id"],
                    prompt_type=row_dict["prompt_type"],
                    prompt_text=row_dict["prompt_text"],
                    response=row_dict["response"],
                    model=row_dict["model"],
                    synced_to_eagle=bool(row_dict["synced_to_eagle"]),
                    created_at=row_dict["result_created_at"]
                )
                results.append((item, result))
            return results

    def get_results_without_artist(self, folder_id: Optional[str] = None) -> list[tuple[ItemRecord, ResultRecord]]:
        """Get tag results that don't contain an artist: tag."""
        with self._get_connection() as conn:
            if folder_id:
                rows = conn.execute("""
                    SELECT i.*, r.id as result_id, r.item_id, r.prompt_type,
                           r.prompt_text, r.response, r.model, r.synced_to_eagle,
                           r.created_at as result_created_at
                    FROM results r
                    JOIN items i ON r.item_id = i.id
                    WHERE r.prompt_type = 'tags'
                      AND r.response NOT LIKE '%artist:%'
                      AND i.eagle_folder_id = ?
                """, (folder_id,)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT i.*, r.id as result_id, r.item_id, r.prompt_type,
                           r.prompt_text, r.response, r.model, r.synced_to_eagle,
                           r.created_at as result_created_at
                    FROM results r
                    JOIN items i ON r.item_id = i.id
                    WHERE r.prompt_type = 'tags'
                      AND r.response NOT LIKE '%artist:%'
                """).fetchall()

            results = []
            for row in rows:
                row_dict = dict(row)
                item = ItemRecord(
                    id=row_dict["id"],
                    eagle_item_id=row_dict["eagle_item_id"],
                    eagle_folder_id=row_dict["eagle_folder_id"],
                    file_path=row_dict["file_path"],
                    file_name=row_dict["file_name"],
                    content_signature=row_dict["content_signature"],
                    status=row_dict["status"],
                    error_message=row_dict["error_message"],
                    created_at=row_dict["created_at"],
                    processed_at=row_dict["processed_at"]
                )
                result = ResultRecord(
                    id=row_dict["result_id"],
                    item_id=row_dict["item_id"],
                    prompt_type=row_dict["prompt_type"],
                    prompt_text=row_dict["prompt_text"],
                    response=row_dict["response"],
                    model=row_dict["model"],
                    synced_to_eagle=bool(row_dict["synced_to_eagle"]),
                    created_at=row_dict["result_created_at"]
                )
                results.append((item, result))
            return results

    def mark_result_synced(self, result_id: int):
        """Mark a result as synced to Eagle."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE results SET synced_to_eagle = 1 WHERE id = ?",
                (result_id,)
            )

    def mark_result_unsynced(self, result_id: int):
        """Mark a result as not synced (for re-sync after enrichment)."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE results SET synced_to_eagle = 0 WHERE id = ?",
                (result_id,)
            )

    def update_result_response(self, result_id: int, response: str):
        """Update the response text for a result."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE results SET response = ? WHERE id = ?",
                (response, result_id)
            )

    # Statistics

    def get_stats(self, folder_id: Optional[str] = None) -> dict:
        """Get processing statistics."""
        with self._get_connection() as conn:
            where_clause = "WHERE eagle_folder_id = ?" if folder_id else ""
            params = (folder_id,) if folder_id else ()

            total = conn.execute(
                f"SELECT COUNT(*) FROM items {where_clause}", params
            ).fetchone()[0]

            pending = conn.execute(
                f"SELECT COUNT(*) FROM items {where_clause} {'AND' if folder_id else 'WHERE'} status = 'pending'",
                params
            ).fetchone()[0]

            completed = conn.execute(
                f"SELECT COUNT(*) FROM items {where_clause} {'AND' if folder_id else 'WHERE'} status = 'completed'",
                params
            ).fetchone()[0]

            failed = conn.execute(
                f"SELECT COUNT(*) FROM items {where_clause} {'AND' if folder_id else 'WHERE'} status = 'failed'",
                params
            ).fetchone()[0]

            unsynced = conn.execute("""
                SELECT COUNT(*) FROM results r
                JOIN items i ON r.item_id = i.id
                WHERE r.synced_to_eagle = 0
            """ + (f" AND i.eagle_folder_id = ?" if folder_id else ""),
                params
            ).fetchone()[0]

            return {
                "total": total,
                "pending": pending,
                "completed": completed,
                "failed": failed,
                "unsynced_results": unsynced
            }

    # Failure operations

    def add_failure(self, failure: FailureRecord) -> int:
        """Add a failure record. Returns the failure ID."""
        with self._get_connection() as conn:
            cursor = conn.execute("""
                INSERT INTO failures (
                    eagle_item_id, file_name, error_type, error_message, traceback, operation
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                failure.eagle_item_id,
                failure.file_name,
                failure.error_type,
                failure.error_message,
                failure.traceback,
                failure.operation
            ))
            return cursor.lastrowid

    def get_failures(
        self,
        operation: Optional[str] = None,
        limit: int = 50
    ) -> list[FailureRecord]:
        """Get failure records, optionally filtered by operation."""
        with self._get_connection() as conn:
            if operation:
                rows = conn.execute("""
                    SELECT * FROM failures
                    WHERE operation = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                """, (operation, limit)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT * FROM failures
                    ORDER BY created_at DESC
                    LIMIT ?
                """, (limit,)).fetchall()
            return [FailureRecord(**dict(row)) for row in rows]

    def clear_failures(self, operation: Optional[str] = None):
        """Clear failure records, optionally filtered by operation."""
        with self._get_connection() as conn:
            if operation:
                conn.execute("DELETE FROM failures WHERE operation = ?", (operation,))
            else:
                conn.execute("DELETE FROM failures")

    def count_failures(self, operation: Optional[str] = None) -> int:
        """Count failure records, optionally filtered by operation."""
        with self._get_connection() as conn:
            if operation:
                row = conn.execute(
                    "SELECT COUNT(*) FROM failures WHERE operation = ?",
                    (operation,)
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) FROM failures").fetchone()
            return row[0] if row else 0

    # Batch run operations

    def start_batch_run(
        self,
        folder_id: str,
        folder_name: str,
        profile: str,
        total_items: int
    ) -> int:
        """Start a new batch run. Returns the batch ID."""
        with self._get_connection() as conn:
            cursor = conn.execute("""
                INSERT INTO batch_runs (
                    eagle_folder_id, folder_name, profile, total_items, status
                ) VALUES (?, ?, ?, ?, 'running')
            """, (folder_id, folder_name, profile, total_items))
            return cursor.lastrowid

    def update_batch_progress(
        self,
        batch_id: int,
        processed: int,
        skipped: int,
        failed: int
    ):
        """Update progress counts for a batch run."""
        with self._get_connection() as conn:
            conn.execute("""
                UPDATE batch_runs
                SET processed_count = ?, skipped_count = ?, failed_count = ?
                WHERE id = ?
            """, (processed, skipped, failed, batch_id))

    def complete_batch_run(self, batch_id: int, status: str = "completed"):
        """Mark a batch run as complete or interrupted."""
        with self._get_connection() as conn:
            conn.execute("""
                UPDATE batch_runs
                SET status = ?, completed_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (status, batch_id))

    def get_incomplete_batch(
        self,
        folder_id: Optional[str] = None
    ) -> Optional[BatchRun]:
        """Get the most recent incomplete batch run, optionally for a specific folder."""
        with self._get_connection() as conn:
            if folder_id:
                row = conn.execute("""
                    SELECT * FROM batch_runs
                    WHERE (status = 'running' OR status = 'interrupted')
                      AND eagle_folder_id = ?
                    ORDER BY started_at DESC
                    LIMIT 1
                """, (folder_id,)).fetchone()
            else:
                row = conn.execute("""
                    SELECT * FROM batch_runs
                    WHERE status = 'running' OR status = 'interrupted'
                    ORDER BY started_at DESC
                    LIMIT 1
                """).fetchone()
            if row:
                return BatchRun(**dict(row))
            return None

    def get_batch_history(self, limit: int = 5) -> list[BatchRun]:
        """Get recent batch runs."""
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT * FROM batch_runs
                ORDER BY started_at DESC
                LIMIT ?
            """, (limit,)).fetchall()
            return [BatchRun(**dict(row)) for row in rows]

    # Reset operations

    def reset_folder(self, folder_id: str):
        """Reset all items in a folder to pending status."""
        with self._get_connection() as conn:
            # Delete results for items in this folder
            conn.execute("""
                DELETE FROM results WHERE item_id IN (
                    SELECT id FROM items WHERE eagle_folder_id = ?
                )
            """, (folder_id,))
            # Reset item status
            conn.execute(
                "UPDATE items SET status = 'pending', processed_at = NULL WHERE eagle_folder_id = ?",
                (folder_id,)
            )

    def reset_item(self, eagle_item_id: str):
        """Reset a single item to pending status."""
        with self._get_connection() as conn:
            item = conn.execute(
                "SELECT id FROM items WHERE eagle_item_id = ?",
                (eagle_item_id,)
            ).fetchone()
            if item:
                conn.execute("DELETE FROM results WHERE item_id = ?", (item["id"],))
                conn.execute(
                    "UPDATE items SET status = 'pending', processed_at = NULL WHERE id = ?",
                    (item["id"],)
                )


def get_database(db_path: Optional[Path] = None) -> Database:
    """Get a database instance. Defaults to qwen_tagger.db in current directory."""
    if db_path is None:
        db_path = Path("qwen_tagger.db")
    return Database(db_path)
