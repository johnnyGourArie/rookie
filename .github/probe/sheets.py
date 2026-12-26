"""Pictures from SHOTS as contact sheets, printed as text, because this log is all that comes home."""
import base64, io, sys
from pathlib import Path
from PIL import Image
for folder in sorted(Path(sys.argv[1]).iterdir()):
    files = sorted(folder.glob("*.png"))
    if not files: continue
    phone = Image.open(files[0]).width < 1600
    wide, per_row = (250, 8) if phone else (470, 4)
    tiles = [im.resize((wide, im.height * wide // im.width)) for im in (Image.open(f).convert("RGB") for f in files)]
    tall = max(t.height for t in tiles); tiles = [t for t in tiles][:24]
    sheet = Image.new("RGB", (per_row * (wide + 8), ((len(tiles) - 1) // per_row + 1) * (tall + 8)), "#777")
    for i, t in enumerate(tiles): sheet.paste(t, ((i % per_row) * (wide + 8), (i // per_row) * (tall + 8)))
    data = io.BytesIO(); sheet.save(data, "JPEG", quality=58)
    text = base64.b64encode(data.getvalue()).decode()
    for n in range(0, len(text), 6000): print(f"IMG {folder.name} {n // 6000} {text[n:n + 6000]}")
