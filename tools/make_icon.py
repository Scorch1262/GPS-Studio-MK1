#!/usr/bin/env python3
"""Zeichnet das Programm-Icon (assets/icon.ico + gps_studio/data/icon.png)."""
from pathlib import Path
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parent.parent
S = 512
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((16, 16, S - 16, S - 16), radius=110, fill=(24, 28, 34, 255), outline=(38, 43, 51, 255), width=8)
c = S // 2
teal, amber = (53, 208, 186, 255), (255, 184, 77, 255)
for r, w in ((170, 14), (112, 10), (56, 8)):
    d.ellipse((c - r, c - r, c + r, c + r), outline=teal if r == 170 else (42, 168, 151, 255), width=w)
d.line((c, 70, c, S - 70), fill=(38, 43, 51, 255), width=6)
d.line((70, c, S - 70, c), fill=(38, 43, 51, 255), width=6)
for (x, y, col) in ((c + 105, c - 80, amber), (c - 120, c - 40, teal), (c + 20, c + 140, (93, 169, 255, 255))):
    d.ellipse((x - 22, y - 22, x + 22, y + 22), fill=col, outline=(11, 13, 16, 255), width=5)
d.ellipse((c - 20, c - 20, c + 20, c + 20), fill=(230, 233, 238, 255), outline=(11, 13, 16, 255), width=5)
(root / "assets").mkdir(exist_ok=True)
(root / "gps_studio" / "data").mkdir(parents=True, exist_ok=True)
img.save(root / "gps_studio" / "data" / "icon.png")
img.save(root / "assets" / "icon.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("Icon geschrieben")
