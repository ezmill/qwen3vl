# Image Genealogy Feature Specification

## Overview

A system for tracking and visualizing the lineage of AI-generated images by parsing ComfyUI workflow metadata to identify source images used in generation. This creates a multi-generational graph showing how images relate to each other across the creative process.

## Problem Statement

When working with AI image generation, source images (style references, controlnet inputs, img2img bases) are often reused across many generations. Currently, there's no way to:

1. See which source images influenced a particular output
2. Find all derivatives spawned from a prolific source image
3. Trace the full ancestry of an image back to its original non-AI sources
4. Understand the creative genealogy of a body of work

## Goals

- Parse ComfyUI metadata to extract image-to-image relationships
- Build a traversable graph of image genealogy
- Display genealogy inline on blog post pages
- Support both blog posts and non-blog source images as nodes
- Handle multi-generational chains with full traversal

## Non-Goals (Initial Implementation)

- Force-directed graph visualization (future enhancement)
- Automatic pattern detection (heavily-reused sources, long chains, etc.)
- Weighting relationships by node type (IPAdapter vs ControlNet vs direct input)
- Processing the full 33K image library (scope to blog posts only)

---

## Technical Design

### Graph Model

**Multi-generational directed graph with cycles allowed**

- Images can be both sources (parents) and derivatives (children)
- A single image may have multiple parents (multiple source inputs)
- A single image may have many children (used as source for many generations)
- Cycles are permitted (A→B→A is valid when A_v2 uses B which used A_v1)
- Full traversal: trace ancestry back to original non-AI sources

### Data Storage

**Separate SQLite database** (`genealogy.db`)

Rationale: Keeps genealogy concerns decoupled from qwen-tagger's existing database. Allows independent schema evolution and simpler data management.

#### Schema

```sql
-- Core image nodes
CREATE TABLE images (
    id TEXT PRIMARY KEY,           -- SHA-256 hash or Eagle item ID
    filename TEXT NOT NULL,        -- Original filename (for matching)
    filepath TEXT,                 -- Full path if known
    eagle_item_id TEXT,            -- Eagle ID if in Eagle library
    is_blog_post BOOLEAN DEFAULT FALSE,
    is_ai_generated BOOLEAN,       -- Has ComfyUI metadata
    created_at TIMESTAMP,
    metadata_json TEXT             -- Stored workflow metadata (internal use)
);

-- Relationships between images
CREATE TABLE relationships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id TEXT NOT NULL,       -- Source image
    child_id TEXT NOT NULL,        -- Generated image
    workflow_hash TEXT,            -- Hash of the workflow that created this relationship
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (parent_id) REFERENCES images(id),
    FOREIGN KEY (child_id) REFERENCES images(id),
    UNIQUE(parent_id, child_id)    -- No duplicate relationships
);

-- Sibling groups (multiple outputs from same workflow)
CREATE TABLE sibling_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_hash TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE sibling_members (
    group_id INTEGER NOT NULL,
    image_id TEXT NOT NULL,
    FOREIGN KEY (group_id) REFERENCES sibling_groups(id),
    FOREIGN KEY (image_id) REFERENCES images(id),
    PRIMARY KEY (group_id, image_id)
);

-- Indexes for performance
CREATE INDEX idx_relationships_parent ON relationships(parent_id);
CREATE INDEX idx_relationships_child ON relationships(child_id);
CREATE INDEX idx_images_filename ON images(filename);
CREATE INDEX idx_images_is_blog_post ON images(is_blog_post);
```

### Source Identification

**Primary method: ComfyUI embedded metadata**

ComfyUI stores workflow JSON in PNG metadata. This contains references to input images by filename.

**Matching strategy: Filename only**

- Extract filenames from ComfyUI metadata
- Match against known images by filename
- Rationale: Simple, fast, sufficient for single-machine workflow

**Source locations to search:**
- `ComfyUI/input/` directory
- Eagle library
- Other configured paths on the local machine

**Validation rule: No orphans**

A source image must be confirmed to exist in the graph. If a referenced filename cannot be found, it is:
1. Logged as unresolved
2. Not included in the genealogy
3. Flagged for manual review if needed

### Integration Points

#### qwen-tagger Integration

Genealogy extraction runs **during the existing qwen-tagger process** when processing ComfyUI images (the "work" profile).

New CLI command or flag:
```bash
qwen-tagger process --folder "Blog" --profile work  # Extracts genealogy automatically
qwen-tagger genealogy export --output genealogy.json  # Export for blog build
```

#### Blog Build Integration

**Recommended approach: Exported JSON**

1. qwen-tagger exports genealogy data to JSON files
2. Astro build reads JSON during preprocessing
3. Genealogy data is baked into static pages

```
genealogy-export/
├── images.json          # All image nodes
├── relationships.json   # Parent-child relationships
└── siblings.json        # Sibling group mappings
```

This keeps the blog build simple (no SQLite dependency) while allowing the qwen-tagger workflow to manage the source of truth.

---

## User Interface

### Post Page Genealogy Display

**Location:** Inline on post pages, visible by default

**Layout:**
```
┌─────────────────────────────────────────┐
│              [Main Image]               │
├─────────────────────────────────────────┤
│  Created from:                          │
│  [thumb1] [thumb2] [thumb3]             │
│                                         │
│  Used to create:                        │
│  [thumb4] [thumb5] [thumb6] [thumb7]    │
└─────────────────────────────────────────┘
```

**Bi-directional display:**
- "Created from" section shows parent images (sources)
- "Used to create" section shows child images (derivatives)

**Thumbnail behavior:**
- All thumbnails appear at same size (no visual distinction for non-blog sources)
- Click opens image in existing lightbox modal
- Non-blog sources show in modal but have no "View Post" link

**Full traversal:**
- When viewing a parent/child in the modal, its genealogy is also shown
- User can traverse the entire graph through the modal interface

### Hub View (Contextual)

When a source image has many derivatives, accessible from within genealogy context:

```
┌─────────────────────────────────────────┐
│  [Source Image]                         │
│  Used as source for 47 images           │
│                                         │
│  [thumb] [thumb] [thumb] [thumb]        │
│  [thumb] [thumb] [thumb] [thumb]        │
│  [thumb] [thumb] [thumb] ...            │
│                                         │
│  [Load more]                            │
└─────────────────────────────────────────┘
```

### Sibling Display

Multiple outputs from the same workflow are grouped as siblings:

```
Created from: [thumb1] [thumb2]
Siblings: [sibling1] [sibling2] [sibling3]
Used to create: [thumb4]
```

---

## Processing Pipeline

### Phase 1: Discovery (Essential)

Before implementation, analyze sample ComfyUI metadata to understand:

1. **Metadata structure variations**
   - How are input images referenced?
   - What node types contain image references?
   - Are paths absolute, relative, or filename-only?

2. **Edge cases**
   - Custom nodes with non-standard image inputs
   - Workflows with no image inputs (text-to-image only)
   - Corrupted or missing metadata

3. **Deliverable:** Document the metadata parsing rules

### Phase 2: Core Implementation

1. **Metadata Parser**
   - Extract ComfyUI workflow from PNG metadata
   - Identify all image input nodes
   - Extract referenced filenames

2. **Image Resolver**
   - Match filenames to known images
   - Search configured directories
   - Log unresolved references

3. **Graph Builder**
   - Create/update image nodes
   - Create relationship edges
   - Detect and group siblings

4. **Export System**
   - Export to JSON for blog consumption
   - Incremental export (only changed data)

### Phase 3: Blog Integration

1. **Data Loading**
   - Read genealogy JSON during Astro build
   - Merge with existing post data

2. **Component Development**
   - Genealogy thumbnail grid component
   - Modal integration for non-blog sources
   - Responsive layout

3. **Build Optimization**
   - Process only blog posts and their ancestors
   - Lazy-load deep ancestry on demand

---

## Concerns & Mitigations

### 1. Data Accuracy (High Priority)

**Concern:** ComfyUI metadata structure may vary, leading to missed or incorrect relationships.

**Mitigations:**
- Discovery phase to analyze real metadata before building parser
- Flexible parser that handles multiple metadata formats
- Logging of unparseable metadata for review
- Manual override capability for edge cases

### 2. UI Complexity (High Priority)

**Concern:** Genealogy display could clutter the post page or confuse users.

**Mitigations:**
- Start with simple inline thumbnails (not complex visualization)
- Clear labeling ("Created from" / "Used to create")
- Progressive disclosure (show immediate connections, allow traversal for more)
- Consider collapsible section if it becomes cluttered

### 3. Performance at Scale (Medium Priority)

**Concern:** With 1K-5K blog images, graph operations and UI rendering could become slow.

**Mitigations:**
- Scope initial processing to blog posts only (not full 33K library)
- Pre-compute and cache genealogy data at build time
- Paginate hub views for prolific sources
- Index database properly for fast lookups

---

## Open Questions

1. **Data bridge:** Should Astro read SQLite directly or rely on JSON export? (Recommendation: JSON export for simplicity)

2. **Source image hosting:** How should non-blog source images be served? (Need to include in build output or reference from local paths?)

3. **Genealogy depth limits:** Should there be a maximum traversal depth for performance, even though full traversal is the goal?

4. **Manual relationship editing:** Should there be a way to manually add/remove relationships for edge cases?

---

## Implementation Phases

### MVP (Phase 1)
- [ ] Discovery: Analyze ComfyUI metadata structure from sample images
- [ ] Basic parser: Extract image references from standard workflow nodes
- [ ] Database: Set up genealogy.db with core schema
- [ ] CLI: Add genealogy extraction to qwen-tagger process
- [ ] Export: JSON export command for blog consumption

### Blog Integration (Phase 2)
- [ ] Astro: Load genealogy data during build
- [ ] Component: Basic genealogy thumbnail display
- [ ] Modal: Show genealogy for images in lightbox
- [ ] Non-blog sources: Include source images in build output

### Polish (Phase 3)
- [ ] Hub view: Page for prolific source images
- [ ] Sibling display: Group multiple outputs visually
- [ ] Performance: Optimize for 5K image scale
- [ ] Error handling: Graceful degradation for missing data

### Future Enhancements
- Force-directed graph visualization
- Automatic pattern detection (heavily-used sources, long chains)
- Relationship weighting by node type
- Full library processing (33K+ images)

---

## Appendix: Interview Summary

Key decisions captured during requirements gathering:

| Topic | Decision |
|-------|----------|
| Graph model | Multi-generational, non-linear |
| Source detection | ComfyUI metadata |
| Relationship types | Treat all as equivalent (for now) |
| Chain depth | Full traversal |
| UI approach | Inline thumbnails (force-graph later) |
| External sources | Include as nodes |
| Missing sources | Must exist, no orphans |
| Data freshness | Incremental (offline work, push changes) |
| Data storage | Separate database |
| Trigger | During qwen-tagger process |
| Click behavior | Modal view |
| Path matching | Filename only |
| Generation metadata | Track internally, not client-facing |
| Visual distinction | None (full thumbnails for all) |
| Cycles | Allowed |
| Hub access | Contextual only |
| Multi-output | Siblings |
| Direction display | Both (parents and children) |
| Scale | 1K-5K blog images initially |
| Pattern detection | Future feature |
| Default visibility | Visible by default |
| Discovery phase | Essential before implementation |
