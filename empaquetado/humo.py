"""Prueba de humo del ejecutable ya compilado: ubica un mapa sintético con cuadrícula
y levanta la interfaz web. Uso: python empaquetado/humo.py ruta/al/ejecutable"""

import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

exe = str(Path(sys.argv[1]).resolve())
tmp = Path(tempfile.mkdtemp())

# un mapa en grados con etiquetas en el margen, como las hojas del USGS
img = Image.new("RGB", (1600, 1200), "white")
d = ImageDraw.Draw(img)
for nombre in ("DejaVuSans.ttf", "arial.ttf", "Arial.ttf"):  # Linux, Windows, macOS
    try:
        fuente = ImageFont.truetype(nombre, 30)
        break
    except OSError:
        continue
else:
    fuente = ImageFont.load_default(size=30)
d.rectangle((150, 150, 1450, 1050), outline="black", width=3)
for i, lon in enumerate((74.0, 73.9, 73.8, 73.7, 73.6)):
    x = 150 + i * 325
    d.line((x, 140, x, 150), fill="black", width=3)
    d.text((x - 50, 95), f"{lon:.1f}°W", fill="black", font=fuente)
for j, lat in enumerate((4.6, 4.5, 4.4, 4.3)):
    y = 150 + j * 300
    d.line((140, y, 150, y), fill="black", width=3)
    d.text((20, y - 18), f"{lat:.1f}°N", fill="black", font=fuente)
mapa = tmp / "sintetico.png"
img.save(mapa)

r = subprocess.run([exe, "ubicar", str(mapa), "--salida", str(tmp / "out"), "--json"],
                   capture_output=True, text=True, timeout=600)
print(r.stderr[-2000:], file=sys.stderr)
res = json.loads(r.stdout)
print("ubicar:", res["estado"], res.get("crs"), res.get("error_medio_m"))
assert res["estado"] == "ubicado", res.get("motivos")
assert (tmp / "out" / "sintetico-georreferenciado.tif").exists()

app = subprocess.Popen([exe, "app", "--puerto", "8799", "--no-abrir"])
try:
    for _ in range(60):
        try:
            html = urllib.request.urlopen("http://127.0.0.1:8799/", timeout=2).read().decode()
            break
        except OSError:
            time.sleep(1)
    else:
        raise SystemExit("la interfaz no respondió")
    assert "superterritorio" in html
    print("app: responde")
finally:
    app.terminate()
