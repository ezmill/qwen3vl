"""
Deep analysis: Find ALL ways images can be referenced in ComfyUI workflows.
"""
import json
from pathlib import Path
from PIL import Image
from collections import defaultdict
import random


def extract_prompt(png_path: str) -> dict | None:
    """Extract prompt data from PNG."""
    try:
        img = Image.open(png_path)
        if "prompt" in img.info:
            return json.loads(img.info["prompt"])
    except Exception as e:
        pass
    return None


def analyze_node_structure(prompt_data: dict) -> dict:
    """Analyze the structure of all nodes to find image-related patterns."""
    analysis = {
        "class_types": defaultdict(int),
        "input_keys_by_class": defaultdict(lambda: defaultdict(int)),
        "potential_image_refs": [],
        "node_connections": [],  # Where images flow between nodes
    }

    for node_id, node_data in prompt_data.items():
        if not isinstance(node_data, dict):
            continue

        class_type = node_data.get("class_type", "unknown")
        analysis["class_types"][class_type] += 1

        inputs = node_data.get("inputs", {})
        for input_key, input_value in inputs.items():
            analysis["input_keys_by_class"][class_type][input_key] += 1

            # Check for image-like references
            if isinstance(input_value, str):
                lower_val = input_value.lower()
                if any(lower_val.endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp']):
                    analysis["potential_image_refs"].append({
                        "node_id": node_id,
                        "class_type": class_type,
                        "input_key": input_key,
                        "value": input_value
                    })

            # Check for node connections (list format [node_id, output_index])
            if isinstance(input_value, list) and len(input_value) == 2:
                if isinstance(input_value[0], str) and isinstance(input_value[1], int):
                    analysis["node_connections"].append({
                        "from_node": input_value[0],
                        "from_output": input_value[1],
                        "to_node": node_id,
                        "to_input": input_key,
                        "to_class": class_type
                    })

    return analysis


def find_image_flow(prompt_data: dict) -> list:
    """
    Trace how images flow through the workflow.
    Start from LoadImage nodes and follow connections.
    """
    # Build a map of node outputs
    node_classes = {}
    for node_id, node_data in prompt_data.items():
        if isinstance(node_data, dict):
            node_classes[node_id] = node_data.get("class_type", "unknown")

    # Find all LoadImage-type nodes
    image_source_nodes = []
    for node_id, class_type in node_classes.items():
        if "loadimage" in class_type.lower() or "load image" in class_type.lower():
            inputs = prompt_data[node_id].get("inputs", {})
            image_name = inputs.get("image", "unknown")
            image_source_nodes.append({
                "node_id": node_id,
                "class_type": class_type,
                "image": image_name
            })

    return image_source_nodes


def main():
    output_dir = Path(r"C:\Users\Ezra\Desktop\EM\2024\ComfyUI\output")

    # Collect all PNG files
    all_pngs = list(output_dir.glob("**/*.png"))
    print(f"Found {len(all_pngs)} PNG files total")

    # Sample randomly for broader coverage
    sample_size = min(50, len(all_pngs))
    sample_files = random.sample(all_pngs, sample_size)

    print(f"Analyzing {sample_size} random samples...\n")

    # Aggregate stats
    all_class_types = defaultdict(int)
    all_input_keys = defaultdict(lambda: defaultdict(int))
    image_loading_nodes = defaultdict(int)
    files_with_metadata = 0
    files_without_metadata = 0
    unique_image_refs = set()

    for png_file in sample_files:
        prompt = extract_prompt(str(png_file))
        if not prompt:
            files_without_metadata += 1
            continue

        files_with_metadata += 1
        analysis = analyze_node_structure(prompt)

        for ct, count in analysis["class_types"].items():
            all_class_types[ct] += count

        for ct, keys in analysis["input_keys_by_class"].items():
            for key, count in keys.items():
                all_input_keys[ct][key] += count

        for ref in analysis["potential_image_refs"]:
            unique_image_refs.add(ref["value"])
            image_loading_nodes[ref["class_type"]] += 1

    # Report
    print("=" * 70)
    print("METADATA COVERAGE")
    print("=" * 70)
    print(f"Files with ComfyUI metadata: {files_with_metadata}")
    print(f"Files without metadata: {files_without_metadata}")

    print("\n" + "=" * 70)
    print("IMAGE LOADING NODE TYPES")
    print("=" * 70)
    for class_type, count in sorted(image_loading_nodes.items(), key=lambda x: -x[1]):
        print(f"  {class_type}: {count} references")

    print("\n" + "=" * 70)
    print("UNIQUE IMAGE REFERENCES (sample)")
    print("=" * 70)
    for img in list(unique_image_refs)[:20]:
        print(f"  - {img}")
    if len(unique_image_refs) > 20:
        print(f"  ... and {len(unique_image_refs) - 20} more")

    print("\n" + "=" * 70)
    print("TOP NODE TYPES BY FREQUENCY")
    print("=" * 70)
    for ct, count in sorted(all_class_types.items(), key=lambda x: -x[1])[:30]:
        print(f"  {ct}: {count}")

    # Find nodes that might receive images as input
    print("\n" + "=" * 70)
    print("NODES WITH 'IMAGE' IN INPUT KEYS")
    print("=" * 70)
    for ct, keys in all_input_keys.items():
        image_keys = [k for k in keys if "image" in k.lower()]
        if image_keys:
            print(f"\n  {ct}:")
            for k in image_keys:
                print(f"    - {k}: {keys[k]} occurrences")


if __name__ == "__main__":
    main()
