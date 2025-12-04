import sqlite3

conn = sqlite3.connect('qwen_tagger.db')

# Count with/without artist tags
cur = conn.execute("SELECT COUNT(*) FROM results WHERE response LIKE '%artist:%'")
with_artist = cur.fetchone()[0]

cur = conn.execute("SELECT COUNT(*) FROM results WHERE response NOT LIKE '%artist:%'")
without_artist = cur.fetchone()[0]

print(f'Items WITH artist tags: {with_artist}')
print(f'Items WITHOUT artist tags: {without_artist}')
print()

# Show some without artist
cur = conn.execute("SELECT i.file_name FROM items i JOIN results r ON i.id=r.item_id WHERE r.response NOT LIKE '%artist:%' LIMIT 35")
print('Items without artist tags:')
for r in cur.fetchall():
    print(f'  - {r[0][:60]}')
