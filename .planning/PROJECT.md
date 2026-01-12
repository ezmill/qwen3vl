# Qwen Tagger

## What This Is

An AI-powered image tagging and genealogy tracking system for ComfyUI-generated images managed in Eagle. Uses local Ollama inference (Qwen3-VL) to analyze images and extract semantic tags, while tracking image lineage through ComfyUI workflow metadata to show which source images contributed to each generated output.

## Core Value

Accurate genealogy links — correctly capturing which source images contributed to each generated image, enabling visual exploration of image family trees on the blog.

## Requirements

### Validated

- ✓ Vision-based AI tagging via Ollama/Qwen3-VL — existing
- ✓ Eagle API integration (read items, sync tags) — existing
- ✓ Dual database system (qwen_tagger.db + genealogy.db) — existing
- ✓ ComfyUI PNG metadata extraction — existing
- ✓ Content signature change detection (skip unchanged) — existing
- ✓ Profile-based prompts (reference vs work) — existing
- ✓ CLI interface via Typer — existing
- ✓ Genealogy building from LoadImage nodes — existing

### Active

- [ ] Fully automated batch processing (overnight runs for 33K images)
- [ ] Resume capability (pick up where interrupted)
- [ ] Skip-and-continue error handling with proper logging
- [ ] Improved processing throughput
- [ ] Complete genealogy coverage for all ComfyUI images

### Out of Scope

- Web UI/dashboard — CLI only, blog handles visualization
- Multi-machine distributed processing — single machine is sufficient
- Cloud inference APIs — Ollama local only, no external API calls
- New tag profiles — existing reference/work profiles are adequate

## Context

**Scale:** ~33,000 ComfyUI images in Eagle awaiting processing. Current system works but lacks robustness for large unattended batch runs.

**Pain Points:**
- Processing is too slow (Ollama inference suspected bottleneck)
- Cannot resume if interrupted — must restart from beginning
- Silent failures make debugging difficult

**Blog Integration:** The blog at `C:/Users/Ezra/Desktop/EM/2026/blog` displays genealogy data and tags from this system. Current DB schema works; blog may expand to WebGL visualization of complex image family trees.

**Technical Debt (from codebase analysis):**
- Broad exception handling causes silent failures
- No logging framework (print only)
- N+1 query patterns in genealogy export
- Hardcoded Windows paths in some areas

## Constraints

- **Inference:** Must use Ollama locally — no cloud APIs or external inference services
- **Blog Compatibility:** DB schema changes must remain compatible with blog project
- **Platform:** Windows development environment

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Skip-and-continue errors | User wants overnight runs that complete despite failures | — Pending |
| Genealogy as core value | Tags are useful but genealogy links are the differentiator | — Pending |
| No UI in qwen-tagger | Blog handles visualization, this stays CLI | — Pending |

---
*Last updated: 2026-01-12 after initialization*
