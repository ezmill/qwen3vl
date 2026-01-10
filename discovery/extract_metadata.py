"""
Discovery script: Extract and analyze ComfyUI metadata from PNG files.
"""
import json
import sys
from pathlib import Path
from PIL import Image


def extract_comfyui_metadata(png_path: str) -> dict:
    """Extract ComfyUI workflow and prompt metadata from PNG."""
    img = Image.open(png_path)

    result = {
        "file": png_path,
        "metadata_keys": list(img.info.keys()),
        "workflow": None,
        "prompt": None,
    }

    # ComfyUI stores data in 'workflow' and 'prompt' keys
    if "workflow" in img.info:
        try:
            result["workflow"] = json.loads(img.info["workflow"])
        except json.JSONDecodeError:
            result["workflow"] = img.info["workflow"]

    if "prompt" in img.info:
        try:
            result["prompt"] = json.loads(img.info["prompt"])
        except json.JSONDecodeError:
            result["prompt"] = img.info["prompt"]

    return result


def find_image_inputs(prompt_data: dict) -> list:
    """
    Find all image input references in ComfyUI prompt data.
    Returns list of dicts with node info and image references.
    """
    image_inputs = []

    if not isinstance(prompt_data, dict):
        return image_inputs

    for node_id, node_data in prompt_data.items():
        if not isinstance(node_data, dict):
            continue

        class_type = node_data.get("class_type", "")
        inputs = node_data.get("inputs", {})

        # Check for direct image loading nodes
        if class_type in ["LoadImage", "LoadImageMask"]:
            if "image" in inputs:
                image_inputs.append({
                    "node_id": node_id,
                    "class_type": class_type,
                    "input_type": "image",
                    "value": inputs["image"]
                })

        # Check for any input that looks like an image filename
        for input_name, input_value in inputs.items():
            if isinstance(input_value, str):
                # Check for common image extensions
                lower_val = input_value.lower()
                if any(lower_val.endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.webp', '.gif']):
                    image_inputs.append({
                        "node_id": node_id,
                        "class_type": class_type,
                        "input_type": input_name,
                        "value": input_value
                    })

    return image_inputs


def analyze_file(png_path: str, verbose: bool = False):
    """Analyze a single PNG file."""
    print(f"\n{'='*60}")
    print(f"FILE: {png_path}")
    print('='*60)

    try:
        metadata = extract_comfyui_metadata(png_path)
    except Exception as e:
        print(f"ERROR: {e}")
        return None

    print(f"Metadata keys found: {metadata['metadata_keys']}")

    if metadata['prompt']:
        print(f"\nPrompt data: Found {len(metadata['prompt'])} nodes")

        # Find image inputs
        image_inputs = find_image_inputs(metadata['prompt'])

        if image_inputs:
            print(f"\nIMAGE INPUTS FOUND ({len(image_inputs)}):")
            for inp in image_inputs:
                print(f"  - Node {inp['node_id']} ({inp['class_type']})")
                print(f"    {inp['input_type']}: {inp['value']}")
        else:
            print("\nNo image inputs found (likely text-to-image)")

        if verbose:
            print("\n--- Full prompt data ---")
            print(json.dumps(metadata['prompt'], indent=2)[:3000])
    else:
        print("No prompt data found")

    if metadata['workflow'] and verbose:
        print(f"\nWorkflow data: Found {len(metadata['workflow'].get('nodes', []))} nodes")

    return metadata


if __name__ == "__main__":
    # Sample files to analyze
    output_dir = Path(r"C:\Users\Ezra\Desktop\EM\2024\ComfyUI\output")

    # Find some PNG files to analyze
    sample_files = []

    # Get some from root
    sample_files.extend(list(output_dir.glob("*.png"))[:3])

    # Get some from subdirectories
    for subdir in output_dir.iterdir():
        if subdir.is_dir() and subdir.name != "_output_images_will_be_put_here":
            pngs = list(subdir.glob("*.png"))[:2]
            sample_files.extend(pngs)
            if len(sample_files) >= 10:
                break

    print(f"Analyzing {len(sample_files)} sample files...")

    all_class_types = set()
    all_image_inputs = []

    for png_file in sample_files:
        metadata = analyze_file(str(png_file), verbose=False)
        if metadata and metadata['prompt']:
            for node_id, node_data in metadata['prompt'].items():
                if isinstance(node_data, dict):
                    all_class_types.add(node_data.get("class_type", "unknown"))

            image_inputs = find_image_inputs(metadata['prompt'])
            all_image_inputs.extend(image_inputs)

    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    print(f"\nUnique node class types found:")
    for ct in sorted(all_class_types):
        print(f"  - {ct}")

    print(f"\nTotal image inputs found: {len(all_image_inputs)}")
    if all_image_inputs:
        print("\nImage input patterns:")
        class_types = {}
        for inp in all_image_inputs:
            ct = inp['class_type']
            class_types[ct] = class_types.get(ct, 0) + 1
        for ct, count in sorted(class_types.items(), key=lambda x: -x[1]):
            print(f"  - {ct}: {count} inputs")
