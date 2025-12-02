# qwen-tagger

Batch image captioning/tagging with Qwen3-VL via Ollama, integrated with Eagle.

## Installation

```bash
pip install -e .
```

## Usage

```bash
# Check Eagle and Ollama are running
qwen-tagger check

# List Eagle folders
qwen-tagger folders

# Process images with a profile
qwen-tagger process --folder-id FOLDER_ID --profile reference
qwen-tagger process --folder-id FOLDER_ID --profile work

# Sync tags back to Eagle
qwen-tagger sync

# View status
qwen-tagger status
```

## Profiles

- **reference**: For art/photo references - visual analysis only
- **work**: For your ComfyUI-generated images - visual + metadata extraction

## Requirements

- Python 3.10+
- Ollama with qwen3-vl:8b model
- Eagle app running
