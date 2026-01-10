# ComfyUI Metadata Discovery Report

## Summary

Analysis of 50 random PNG files from ~51K total outputs revealed consistent metadata structure suitable for genealogy extraction.

## Metadata Structure

ComfyUI embeds two JSON objects in PNG metadata:
- **`prompt`**: The executed workflow with all node configurations and values
- **`workflow`**: The visual node graph (positions, connections for the UI)

For genealogy purposes, we need the **`prompt`** data.

## Image Loading Nodes

Only these node types contain **actual file references** (not node connections):

| Node Class | Count | Input Key | Notes |
|------------|-------|-----------|-------|
| `LoadImage` | 262 | `image` | Primary method, filename only |
| `VHS_LoadImagePath` | 21 | `image` | Video Helper Suite node |
| `Load image with metadata [Crystools]` | 16 | `image` | Preserves metadata |
| `Load Image Batch` | 6 | `pattern` | Glob pattern (e.g., `*.jpg`) |
| `LoadImageMask` | 3 | `image` | For mask loading |

### Important Distinction

Many nodes have `image` inputs (e.g., `IPAdapterEncoder`, `CLIPVisionEncode`, `Canny`) but these receive images via **node connections**, not file references. The connection format is:
```json
"image": ["135", 0]  // [source_node_id, output_index]
```

vs. file reference format:
```json
"image": "filename.png"  // string filename
```

## File Reference Format

All image references are **filenames only**, not full paths:
- `ComfyUI_03545_.png`
- `Paul Sietsema Matthew Marks Gallery (3).jpg`
- `DSCF4771 (4).png`

No absolute or relative paths were observed in the metadata.

## Source Image Locations

- **ComfyUI input directory**: `C:\Users\Ezra\Desktop\EM\2024\ComfyUI\input`
- **File count**: 7,871 files
- **Expected behavior**: ComfyUI resolves filenames from the input directory

## Eagle Library Structure

- **Generated outputs**: Imported into Eagle under `/ComfyUI` folder path
- **Workflow**: `ComfyUI/output/` → Eagle `/ComfyUI` → Blog
- **Metadata preserved**: Eagle items retain embedded ComfyUI JSON from PNGs

This means genealogy can be built entirely from Eagle data:
1. Blog posts come from Eagle
2. Generated images in Eagle have workflow metadata
3. Source filenames can be matched against Eagle library OR `ComfyUI/input/`

## Edge Cases Identified

1. **Glob patterns**: `Load Image Batch` uses `pattern: "*.jpg"` instead of specific filenames
   - These cannot be traced to specific sources without additional context

2. **Temp files**: Some references like `viewfilename=ComfyUI_temp_vgxxq_00004_.png` may be temporary

3. **Special characters**: Filenames with unicode characters work fine (e.g., `František Kupka - Artworks...`)

4. **Missing metadata**: Post-processed images (e.g., Topaz upscaled) lose ComfyUI metadata

## Recommended Parser Implementation

```python
IMAGE_LOADING_NODES = {
    "LoadImage": "image",
    "LoadImageMask": "image",
    "VHS_LoadImagePath": "image",
    "Load image with metadata [Crystools]": "image",
    # Skip "Load Image Batch" for now - uses glob patterns
}

def extract_image_sources(prompt_data: dict) -> list[str]:
    """Extract source image filenames from ComfyUI prompt data."""
    sources = set()

    for node_id, node_data in prompt_data.items():
        if not isinstance(node_data, dict):
            continue

        class_type = node_data.get("class_type", "")
        if class_type not in IMAGE_LOADING_NODES:
            continue

        input_key = IMAGE_LOADING_NODES[class_type]
        inputs = node_data.get("inputs", {})

        if input_key in inputs:
            value = inputs[input_key]
            # Must be a string (filename), not a list (node connection)
            if isinstance(value, str):
                sources.add(value)

    return list(sources)
```

## Metadata Coverage

- **Files with metadata**: 50/50 (100% in sample)
- **Expected real-world**: ~95%+ (post-processing strips metadata)

## Node Frequency (Top 10)

| Node Type | Count |
|-----------|-------|
| PreviewImage | 282 |
| LoadImage | 262 |
| CLIPTextEncode | 179 |
| VAEDecode | 162 |
| CM_IntBinaryOperation | 156 |
| Load Image Batch | 146 |
| ImageResizeKJ | 139 |
| ImageScale | 130 |
| ControlNetLoader | 127 |
| CLIPVisionEncode | 116 |

## Workflow Complexity

Observed workflows ranged from:
- **Simple**: 4 nodes, 1 image input (basic img2img)
- **Complex**: 232 nodes, 22+ image inputs (multi-reference compositing)

## Next Steps

1. Implement parser using the `IMAGE_LOADING_NODES` map above
2. Build filename → Eagle ID mapping from the input directory
3. Handle missing source images gracefully (log, don't fail)
4. Consider adding `Load Image Batch` support later (requires glob resolution)
