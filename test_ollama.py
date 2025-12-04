import asyncio
import sys
from qwen_tagger.ollama_client import OllamaClient
from qwen_tagger.eagle_client import EagleClient

def log(msg):
    print(msg, flush=True)

async def test():
    log("Starting test...")

    ollama = OllamaClient()
    eagle = EagleClient()

    log("Getting library path...")
    lib_path = await eagle.get_library_path()
    log(f"Library path: {lib_path}")

    log("Getting items...")
    items = await eagle.get_items('LH59QLPUY8O0L', limit=1)
    if not items:
        log("No items found")
        return

    item = items[0]
    test_image = eagle.get_image_path(item, lib_path)

    log(f"Item: {item.name}")
    log(f"Image path: {test_image}")
    log(f"Exists: {test_image.exists()}")

    if not test_image.exists():
        log(f"Image not found!")
        return

    prompt = "Describe this image briefly."

    log("Calling Ollama...")
    result = await ollama.generate(str(test_image), prompt)
    log(f"Result: {result[:500]}...")

if __name__ == "__main__":
    asyncio.run(test())
