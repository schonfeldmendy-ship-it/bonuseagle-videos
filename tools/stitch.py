import sys
from PIL import Image
name, a, b, c, d = sys.argv[1:6]
tiles = [Image.open(p).convert("RGB") for p in (a, b, c, d)]
w, h = tiles[0].size
out = Image.new("RGB", (w * 2, h * 2))
for i, t in enumerate(tiles):
    out.paste(t, ((i % 2) * w, (i // 2) * h))
out.save(f"/home/claude/video/img/{name}.jpg", quality=93)
print(name, out.size)
