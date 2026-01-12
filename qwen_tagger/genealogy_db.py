"""SQLite database for image genealogy relationships.

Separate from the main qwen-tagger database to keep concerns decoupled.
Tracks parent-child relationships between images based on ComfyUI workflows.
"""

import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Optional
from contextlib import contextmanager
from pydantic import BaseModel


class ImageNode(BaseModel):
    """An image node in the genealogy graph."""
    id: Optional[int] = None
    filename: str  # Primary identifier for matching
    filepath: Optional[str] = None  # Full path if known
    eagle_item_id: Optional[str] = None  # Eagle ID if in Eagle library
    is_blog_post: bool = False  # Whether this is a published blog post
    is_ai_generated: bool = False  # Has ComfyUI metadata
    created_at: Optional[datetime] = None


class Relationship(BaseModel):
    """A parent-child relationship between images."""
    id: Optional[int] = None
    parent_id: int  # ID of the source image
    child_id: int  # ID of the generated image
    workflow_hash: Optional[str] = None  # Hash to identify the workflow
    created_at: Optional[datetime] = None


class SiblingGroup(BaseModel):
    """A group of images generated from the same workflow."""
    id: Optional[int] = None
    workflow_hash: str
    created_at: Optional[datetime] = None


GENEALOGY_SCHEMA = """
-- Core image nodes
CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    filepath TEXT,
    eagle_item_id TEXT UNIQUE,
    is_blog_post BOOLEAN DEFAULT 0,
    is_ai_generated BOOLEAN DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Relationships between images (parent = source, child = generated)
CREATE TABLE IF NOT EXISTS relationships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER NOT NULL,
    child_id INTEGER NOT NULL,
    workflow_hash TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (parent_id) REFERENCES images(id),
    FOREIGN KEY (child_id) REFERENCES images(id),
    UNIQUE(parent_id, child_id)
);

-- Sibling groups (multiple outputs from same workflow)
CREATE TABLE IF NOT EXISTS sibling_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sibling_members (
    group_id INTEGER NOT NULL,
    image_id INTEGER NOT NULL,
    FOREIGN KEY (group_id) REFERENCES sibling_groups(id),
    FOREIGN KEY (image_id) REFERENCES images(id),
    PRIMARY KEY (group_id, image_id)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_images_filename ON images(filename);
CREATE INDEX IF NOT EXISTS idx_images_eagle_id ON images(eagle_item_id);
CREATE INDEX IF NOT EXISTS idx_images_is_blog ON images(is_blog_post);
CREATE INDEX IF NOT EXISTS idx_relationships_parent ON relationships(parent_id);
CREATE INDEX IF NOT EXISTS idx_relationships_child ON relationships(child_id);
CREATE INDEX IF NOT EXISTS idx_relationships_workflow ON relationships(workflow_hash);
"""


class GenealogyDatabase:
    """SQLite database manager for image genealogy."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """Initialize the database schema."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._get_connection() as conn:
            conn.executescript(GENEALOGY_SCHEMA)

    @contextmanager
    def _get_connection(self):
        """Get a database connection with WAL mode."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # -------------------------------------------------------------------------
    # Image operations
    # -------------------------------------------------------------------------

    def get_image_by_id(self, image_id: int) -> Optional[ImageNode]:
        """Get an image by its database ID."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM images WHERE id = ?", (image_id,)
            ).fetchone()
            if row:
                return ImageNode(**dict(row))
            return None

    def get_images_by_ids(self, image_ids: list[int]) -> list[ImageNode]:
        """Get multiple images by their database IDs in a single query."""
        if not image_ids:
            return []
        with self._get_connection() as conn:
            placeholders = ",".join("?" * len(image_ids))
            rows = conn.execute(
                f"SELECT * FROM images WHERE id IN ({placeholders})",
                image_ids
            ).fetchall()
            return [ImageNode(**dict(row)) for row in rows]

    def get_image_by_filename(self, filename: str) -> Optional[ImageNode]:
        """Get an image by filename."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM images WHERE filename = ?", (filename,)
            ).fetchone()
            if row:
                return ImageNode(**dict(row))
            return None

    def get_image_by_eagle_id(self, eagle_item_id: str) -> Optional[ImageNode]:
        """Get an image by Eagle item ID."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM images WHERE eagle_item_id = ?", (eagle_item_id,)
            ).fetchone()
            if row:
                return ImageNode(**dict(row))
            return None

    def upsert_image(self, image: ImageNode) -> int:
        """Insert or update an image node. Returns the image ID."""
        with self._get_connection() as conn:
            # Try to find existing by eagle_item_id first, then filename
            existing = None
            if image.eagle_item_id:
                existing = conn.execute(
                    "SELECT id FROM images WHERE eagle_item_id = ?",
                    (image.eagle_item_id,)
                ).fetchone()

            if not existing:
                existing = conn.execute(
                    "SELECT id FROM images WHERE filename = ?",
                    (image.filename,)
                ).fetchone()

            if existing:
                conn.execute("""
                    UPDATE images SET
                        filepath = COALESCE(?, filepath),
                        eagle_item_id = COALESCE(?, eagle_item_id),
                        is_blog_post = ?,
                        is_ai_generated = ?
                    WHERE id = ?
                """, (
                    image.filepath,
                    image.eagle_item_id,
                    image.is_blog_post,
                    image.is_ai_generated,
                    existing["id"]
                ))
                return existing["id"]
            else:
                cursor = conn.execute("""
                    INSERT INTO images (
                        filename, filepath, eagle_item_id, is_blog_post, is_ai_generated
                    ) VALUES (?, ?, ?, ?, ?)
                """, (
                    image.filename,
                    image.filepath,
                    image.eagle_item_id,
                    image.is_blog_post,
                    image.is_ai_generated
                ))
                return cursor.lastrowid

    def get_or_create_image(self, filename: str, **kwargs) -> int:
        """Get existing image by filename or create new one. Returns image ID."""
        existing = self.get_image_by_filename(filename)
        if existing:
            return existing.id

        image = ImageNode(filename=filename, **kwargs)
        return self.upsert_image(image)

    def mark_as_blog_post(self, image_id: int, is_blog: bool = True):
        """Mark an image as a blog post."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE images SET is_blog_post = ? WHERE id = ?",
                (is_blog, image_id)
            )

    def get_all_blog_posts(self) -> list[ImageNode]:
        """Get all images marked as blog posts."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM images WHERE is_blog_post = 1"
            ).fetchall()
            return [ImageNode(**dict(row)) for row in rows]

    # -------------------------------------------------------------------------
    # Relationship operations
    # -------------------------------------------------------------------------

    def add_relationship(self, parent_id: int, child_id: int, workflow_hash: str = None) -> Optional[int]:
        """Add a parent-child relationship. Returns relationship ID or None if exists."""
        with self._get_connection() as conn:
            try:
                cursor = conn.execute("""
                    INSERT INTO relationships (parent_id, child_id, workflow_hash)
                    VALUES (?, ?, ?)
                """, (parent_id, child_id, workflow_hash))
                return cursor.lastrowid
            except sqlite3.IntegrityError:
                # Relationship already exists
                return None

    def get_parents(self, image_id: int) -> list[ImageNode]:
        """Get all parent (source) images for an image."""
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT i.* FROM images i
                JOIN relationships r ON i.id = r.parent_id
                WHERE r.child_id = ?
            """, (image_id,)).fetchall()
            return [ImageNode(**dict(row)) for row in rows]

    def get_children(self, image_id: int) -> list[ImageNode]:
        """Get all child (derivative) images for an image."""
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT i.* FROM images i
                JOIN relationships r ON i.id = r.child_id
                WHERE r.parent_id = ?
            """, (image_id,)).fetchall()
            return [ImageNode(**dict(row)) for row in rows]

    def get_all_ancestors(self, image_id: int, max_depth: int = 100) -> list[ImageNode]:
        """Get all ancestors (full traversal up the tree) using recursive CTE."""
        with self._get_connection() as conn:
            rows = conn.execute("""
                WITH RECURSIVE ancestor_tree AS (
                    -- Base case: direct parents of the starting image
                    SELECT parent_id as id FROM relationships WHERE child_id = ?
                    UNION
                    -- Recursive case: parents of parents
                    SELECT r.parent_id FROM relationships r
                    JOIN ancestor_tree a ON r.child_id = a.id
                )
                SELECT DISTINCT i.* FROM images i
                JOIN ancestor_tree a ON i.id = a.id
                LIMIT ?
            """, (image_id, max_depth)).fetchall()
            return [ImageNode(**dict(row)) for row in rows]

    def get_all_descendants(self, image_id: int, max_depth: int = 100) -> list[ImageNode]:
        """Get all descendants (full traversal down the tree)."""
        descendants = []
        visited = {image_id}
        to_visit = [image_id]
        depth = 0

        while to_visit and depth < max_depth:
            current_id = to_visit.pop(0)
            children = self.get_children(current_id)

            for child in children:
                if child.id not in visited:
                    visited.add(child.id)
                    descendants.append(child)
                    to_visit.append(child.id)

            depth += 1

        return descendants

    def get_relationship_count(self, image_id: int) -> dict:
        """Get count of parents and children for an image."""
        with self._get_connection() as conn:
            parent_count = conn.execute(
                "SELECT COUNT(*) FROM relationships WHERE child_id = ?",
                (image_id,)
            ).fetchone()[0]

            child_count = conn.execute(
                "SELECT COUNT(*) FROM relationships WHERE parent_id = ?",
                (image_id,)
            ).fetchone()[0]

            return {
                "parents": parent_count,
                "children": child_count
            }

    # -------------------------------------------------------------------------
    # Sibling operations
    # -------------------------------------------------------------------------

    def add_sibling_group(self, workflow_hash: str, image_ids: list[int]) -> int:
        """Create a sibling group for images from the same workflow."""
        with self._get_connection() as conn:
            # Get or create the sibling group
            existing = conn.execute(
                "SELECT id FROM sibling_groups WHERE workflow_hash = ?",
                (workflow_hash,)
            ).fetchone()

            if existing:
                group_id = existing["id"]
            else:
                cursor = conn.execute(
                    "INSERT INTO sibling_groups (workflow_hash) VALUES (?)",
                    (workflow_hash,)
                )
                group_id = cursor.lastrowid

            # Add members
            for image_id in image_ids:
                try:
                    conn.execute(
                        "INSERT INTO sibling_members (group_id, image_id) VALUES (?, ?)",
                        (group_id, image_id)
                    )
                except sqlite3.IntegrityError:
                    pass  # Already a member

            return group_id

    def get_siblings(self, image_id: int) -> list[ImageNode]:
        """Get sibling images (same workflow, excluding self)."""
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT DISTINCT i.* FROM images i
                JOIN sibling_members sm ON i.id = sm.image_id
                WHERE sm.group_id IN (
                    SELECT group_id FROM sibling_members WHERE image_id = ?
                )
                AND i.id != ?
            """, (image_id, image_id)).fetchall()
            return [ImageNode(**dict(row)) for row in rows]

    # -------------------------------------------------------------------------
    # Statistics and queries
    # -------------------------------------------------------------------------

    def get_stats(self) -> dict:
        """Get overall genealogy statistics."""
        with self._get_connection() as conn:
            total_images = conn.execute("SELECT COUNT(*) FROM images").fetchone()[0]
            blog_posts = conn.execute(
                "SELECT COUNT(*) FROM images WHERE is_blog_post = 1"
            ).fetchone()[0]
            ai_generated = conn.execute(
                "SELECT COUNT(*) FROM images WHERE is_ai_generated = 1"
            ).fetchone()[0]
            total_relationships = conn.execute(
                "SELECT COUNT(*) FROM relationships"
            ).fetchone()[0]
            sibling_groups = conn.execute(
                "SELECT COUNT(*) FROM sibling_groups"
            ).fetchone()[0]

            # Images with most children (prolific sources)
            top_sources = conn.execute("""
                SELECT i.filename, COUNT(r.child_id) as child_count
                FROM images i
                JOIN relationships r ON i.id = r.parent_id
                GROUP BY i.id
                ORDER BY child_count DESC
                LIMIT 10
            """).fetchall()

            return {
                "total_images": total_images,
                "blog_posts": blog_posts,
                "ai_generated": ai_generated,
                "total_relationships": total_relationships,
                "sibling_groups": sibling_groups,
                "top_sources": [
                    {"filename": row["filename"], "children": row["child_count"]}
                    for row in top_sources
                ]
            }

    def get_orphan_images(self) -> list[ImageNode]:
        """Get images with no parents and no children (isolated nodes)."""
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT i.* FROM images i
                WHERE i.id NOT IN (SELECT parent_id FROM relationships)
                  AND i.id NOT IN (SELECT child_id FROM relationships)
            """).fetchall()
            return [ImageNode(**dict(row)) for row in rows]

    def get_root_images(self) -> list[ImageNode]:
        """Get images with no parents (original sources)."""
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT i.* FROM images i
                WHERE i.id NOT IN (SELECT child_id FROM relationships)
                  AND i.id IN (SELECT parent_id FROM relationships)
            """).fetchall()
            return [ImageNode(**dict(row)) for row in rows]


def get_genealogy_database(db_path: Optional[Path] = None) -> GenealogyDatabase:
    """Get a genealogy database instance. Defaults to genealogy.db in current directory."""
    if db_path is None:
        db_path = Path("genealogy.db")
    return GenealogyDatabase(db_path)
