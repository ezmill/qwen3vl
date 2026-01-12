# External Integrations

**Analysis Date:** 2026-01-12

## APIs & External Services

**Ollama (Local LLM Inference):**
- Service: Local vision model inference
- Endpoint: `http://localhost:11434` (configurable)
- SDK/Client: ollama Python package
- Model: `qwen3-vl:8b` for image analysis, `llama3.1:8b` for text extraction
- Files: `qwen_tagger/ollama_client.py`

**Eagle App (Image Management):**
- Service: Local image asset manager
- Endpoint: `http://localhost:41595/api` (configurable)
- SDK/Client: Custom httpx client (`qwen_tagger/eagle_client.py`)
- Endpoints used:
  - `/api/application/info` - Check connection
  - `/api/library/info` - Get library path
  - `/api/folder/list` - List folders with hierarchy
  - `/api/item/list?folders={id}&limit=10000` - Get items in folder
  - `/api/item/info?id={id}` - Get item details
  - `/api/item/update` - Update item tags

**Wikidata SPARQL Endpoint:**
- Service: Artist metadata enrichment
- Endpoint: `https://query.wikidata.org/sparql`
- SDK/Client: httpx with User-Agent header
- Files: `qwen_tagger/wikidata.py`
- Data retrieved: birth/death years, nationality, art movements, occupations

**Yandex Reverse Image Search:**
- Service: Image identification via web search
- Integration: Playwright browser automation
- Files: `qwen_tagger/google_search.py`
- Browser: Chromium headless

## Data Storage

**Databases:**
- SQLite (`qwen_tagger.db`) - Processing results and sync state
  - Tables: items, results, folders
  - Connection: via `qwen_tagger/database.py`
  - Mode: WAL for concurrency

- SQLite (`genealogy.db`) - Image relationship tracking
  - Tables: images, relationships, sibling_groups, sibling_members
  - Connection: via `qwen_tagger/genealogy_db.py`
  - Mode: WAL with foreign keys enabled

**File Storage:**
- Eagle library path (dynamic from API)
- ComfyUI input directory: `C:\Users\Ezra\Desktop\EM\2024\ComfyUI\input` (hardcoded default)

**Caching:**
- None (all database queries direct)

## Authentication & Identity

**Auth Provider:**
- None - Local-only application

**OAuth Integrations:**
- None

## Monitoring & Observability

**Error Tracking:**
- Console output only
- No external error tracking service

**Analytics:**
- None

**Logs:**
- Print statements to stdout/stderr
- No structured logging

## CI/CD & Deployment

**Hosting:**
- Local installation only
- No deployment target

**CI Pipeline:**
- Not configured

## Environment Configuration

**Development:**
- Required: Ollama running with `qwen3-vl:8b` pulled
- Required: Eagle app running
- Optional: Internet for Wikidata and reverse image search
- No .env file required

**Staging:**
- Not applicable (local-only)

**Production:**
- Not applicable (local-only)

## Webhooks & Callbacks

**Incoming:**
- None

**Outgoing:**
- None

---

*Integration audit: 2026-01-12*
*Update when adding/removing external services*
