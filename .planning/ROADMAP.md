# Roadmap: Qwen Tagger

## Overview

Transform the existing qwen-tagger from a working prototype into a robust batch processing system capable of unattended overnight runs on 33K+ images. Focus on logging visibility, skip-and-continue error handling, resume capability, and throughput optimization.

## Domain Expertise

None

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

- [x] **Phase 1: Logging Infrastructure** - Replace print statements with structured logging
- [x] **Phase 2: Error Handling** - Skip-and-continue for unattended batch runs
- [x] **Phase 3: Resume Capability** - Track progress to pick up where interrupted
- [x] **Phase 4: Query Optimization** - Fix N+1 patterns for improved throughput
- [x] **Phase 5: Batch Polish** - Final integration for reliable overnight runs

## Phase Details

### Phase 1: Logging Infrastructure
**Goal**: Replace all print statements with a proper logging framework, enabling visibility into batch processing without cluttering stdout
**Depends on**: Nothing (first phase)
**Research**: Unlikely (standard Python logging patterns)
**Plans**: TBD

Plans:
- [x] 01-01: Set up logging configuration and replace prints

### Phase 2: Error Handling
**Goal**: Implement skip-and-continue error handling so single image failures don't abort entire batch runs
**Depends on**: Phase 1 (logging needed for error visibility)
**Research**: Unlikely (internal refactoring)
**Plans**: TBD

Plans:
- [x] 02-01: Wrap processing loops with try/except and log failures
- [x] 02-02: Create failure tracking for post-run analysis

### Phase 3: Resume Capability
**Goal**: Track processing progress in DB so interrupted runs can resume from last position
**Depends on**: Phase 2 (error handling informs what to skip on resume)
**Research**: Unlikely (DB state tracking with established patterns)
**Plans**: TBD

Plans:
- [x] 03-01: Add progress tracking to database schema
- [x] 03-02: Implement resume logic in CLI commands

### Phase 4: Query Optimization
**Goal**: Fix N+1 query patterns in genealogy export to improve throughput for large datasets
**Depends on**: Phase 1 (logging needed to measure improvements)
**Research**: Unlikely (SQLAlchemy patterns already in codebase)
**Plans**: TBD

Plans:
- [x] 04-01: Profile and optimize genealogy queries

### Phase 5: Batch Polish
**Goal**: Final integration ensuring all components work together for reliable overnight 33K image processing
**Depends on**: Phases 1-4
**Research**: Unlikely (integration of prior work)
**Plans**: TBD

Plans:
- [x] 05-01: End-to-end batch testing and final adjustments

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Logging Infrastructure | 1/1 | Complete | 2026-01-12 |
| 2. Error Handling | 2/2 | Complete | 2026-01-12 |
| 3. Resume Capability | 2/2 | Complete | 2026-01-12 |
| 4. Query Optimization | 1/1 | Complete | 2026-01-12 |
| 5. Batch Polish | 1/1 | Complete | 2026-01-12 |
