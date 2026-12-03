"""De punta a punta con el OCR real: dibujar un mapa, leerlo, ubicarlo y escribir las salidas."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from superterritorio import cli
from superterritorio.salidas import world_file

ANCHO, ALTO = 1800, 1400
MARCO = 140  # margen del marco en píxeles
LON0, LON1, LAT0, LAT1 = -74.5, -73.5, 4.0, 5.0  # extensión dentro del marco


def _fuente(tam):
    for ruta in ("/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default(tam)


def _gt():
    sx = (LON1 - LON0) / (ANCHO - 2 * MARCO)
    sy = (LAT1 - LAT0) / (ALTO - 2 * MARCO)
    return (LON0 - MARCO * sx, sx, 0.0, LAT1 + MARCO * sy, 0.0, -sy)


def _dibujar(ruta: Path):
    img = Image.new("RGB", (ANCHO, ALTO), "white")
    d = ImageDraw.Draw(img)
    f = _fuente(26)
    gt = _gt()
    d.rectangle([MARCO, MARCO, ANCHO - MARCO, ALTO - MARCO], outline="black", width=3)
    for i in range(5):
        lon = LON0 + i * 0.25
        c = (lon - gt[0]) / gt[1]
        d.line([c, MARCO, c, ALTO - MARCO], fill="#999999", width=1)
        g, m = int(abs(lon)), round((abs(lon) % 1) * 60)
        txt = f"{g}°{m:02d}'W"
        w = d.textlength(txt, font=f)
        d.text((c - w / 2, MARCO - 45), txt, font=f, fill="black")
        d.text((c - w / 2, ALTO - MARCO + 15), txt, font=f, fill="black")
    for i in range(5):
        lat = LAT0 + i * 0.25
        r = (lat - gt[3]) / gt[5]
        d.line([MARCO, r, ANCHO - MARCO, r], fill="#999999", width=1)
        g, m = int(lat), round((lat % 1) * 60)
        txt = f"{g}°{m:02d}'N"
        w = d.textlength(txt, font=f)
        d.text((MARCO - w - 12, r - 14), txt, font=f, fill="black")
        d.text((ANCHO - MARCO + 12, r - 14), txt, font=f, fill="black")
    d.text((MARCO, ALTO - 60), "Datum: MAGNA-SIRGAS", font=_fuente(22), fill="black")
    img.save(ruta)


@pytest.mark.ocr
def test_mapa_dibujado(tmp_path):
    mapa = tmp_path / "mapa.png"
    _dibujar(mapa)
    codigo = cli.main(["ubicar", str(mapa), "-o", str(tmp_path / "salida"), "--sin-toponimos"])
    assert codigo == 0
    sal = tmp_path / "salida"
    for ext in (".pgw", ".prj", ".png.aux.xml", ".png.points", ".json", ".html"):
        assert (sal / f"mapa{ext}").exists(), ext
    # el world file coincide con la verdad a menos de 3 píxeles en las esquinas
    a, d, b, e, c, f = (float(x) for x in (sal / "mapa.pgw").read_text().split())
    gt = _gt()
    for col, fila in [(0, 0), (ANCHO, ALTO), (ANCHO, 0)]:
        x = c + (col - 0.5) * a + (fila - 0.5) * b
        y = f + (col - 0.5) * d + (fila - 0.5) * e
        xr = gt[0] + col * gt[1]
        yr = gt[3] + fila * gt[5]
        assert abs(x - xr) / gt[1] < 3 and abs(y - yr) / -gt[5] < 3
    assert "MAGNA" in (sal / "mapa.prj").read_text()
    assert (sal / "mapa.png.points").read_text().startswith("#CRS: ")


def test_world_file_centro_de_pixel():
    texto = world_file((100.0, 2.0, 0.0, 50.0, 0.0, -2.0))
    assert [float(x) for x in texto.split()] == [2.0, 0.0, 0.0, -2.0, 101.0, 49.0]


def test_pdf(tmp_path):
    from superterritorio import imagen

    ruta = tmp_path / "m.pdf"
    Image.new("RGB", (300, 200), "white").save(ruta)
    arr = imagen.cargar(ruta, dpi=144)
    assert arr.ndim == 3 and arr.shape[2] == 3
    with pytest.raises(ValueError):
        imagen.cargar(ruta, pagina=2)
