import asyncio
from qwen_tagger.eagle_client import EagleClient
from qwen_tagger.ollama_client import OllamaClient
from qwen_tagger.database import Database
from qwen_tagger.config import Config, ProcessingOptions
from qwen_tagger.processor import Processor

async def test():
    config = Config()
    eagle = EagleClient()
    ollama = OllamaClient()
    db = Database(config.database_path)

    # Check connection
    connected = await eagle.check_connection()
    print(f'Eagle connected: {connected}')

    # Get ALL items in folder
    items = await eagle.get_items('LH59QLPUY8O0L', limit=0)
    print(f'Got {len(items)} items in folder')

    # Check how many are in database
    in_db = 0
    not_in_db = 0
    for item in items:
        existing = db.get_item_by_eagle_id(item.id)
        if existing:
            in_db += 1
        else:
            not_in_db += 1

    print(f'In database: {in_db}')
    print(f'Not in database (need processing): {not_in_db}')

    # Process all items (no limit)
    processor = Processor(config, db, eagle, ollama)
    options = ProcessingOptions(
        folder_id='LH59QLPUY8O0L',
        profile='reference',
        generate_tags=True,
        generate_caption=False,
        limit=0,  # Process all
        skip_existing=True
    )

    print('Starting processing...')
    result = await processor.process_folder(options)
    print(f'Result: {result}')

asyncio.run(test())
