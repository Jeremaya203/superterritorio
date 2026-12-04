"""Nomenclátor fino de un país a partir de un extracto de OpenStreetMap.

GeoNames trae municipios y veredas, pero no los barrios ni los cerros que
rotulan los mapas de ciudad. Este script los saca de un extracto .osm.pbf
(por ejemplo, el de Geofabrik) y escribe `superterritorio/nomenclator/XX-osm.tsv.gz`.

Requiere GDAL con Python (el del sistema basta; no hace falta en el paquete):

    curl -LO https://download.geofabrik.de/south-america/colombia-latest.osm.pbf
    python3 herramientas/generar_nomenclator_osm.py colombia-latest.osm.pbf CO

Datos © colaboradores de OpenStreetMap, ODbL 1.0 (ver nomenclator/NOTICE.md).
"""

from __future__ import annotations

import argparse
import gzip
import re
import sys
import tempfile
from pathlib import Path

from osgeo import gdal, ogr

gdal.UseExceptions()
gdal.PushErrorHandler("CPLQuietErrorHandler")  # anillos sin cerrar en OSM: avisos sin consecuencia aquí

PLACES = {"neighbourhood": "B", "suburb": "B", "quarter": "B", "borough": "B", "square": "B",
          "locality": "L", "hamlet": "L", "village": "L", "isolated_dwelling": "L"}
NATURAL = {"peak": "T", "hill": "T", "volcano": "T", "ridge": "T"}
CAMPOS = "name,name:es,alt_name,official_name,place,natural"


def osmconf() -> str:
    """osmconf.ini de GDAL con los campos que necesitamos en puntos y polígonos."""
    base = Path(gdal.GetConfigOption("GDAL_DATA") or "/usr/share/gdal") / "osmconf.ini"
    texto = base.read_text()
    texto = re.sub(r"(\[points\][^\[]*?)attributes=[^\n]*", rf"\1attributes={CAMPOS}", texto, flags=re.S)
    texto = re.sub(r"(\[multipolygons\][^\[]*?)attributes=[^\n]*", rf"\1attributes={CAMPOS}", texto, flags=re.S)
    f = tempfile.NamedTemporaryFile("w", suffix=".ini", delete=False)
    f.write(texto)
    f.close()
    return f.name


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pbf", type=Path)
    ap.add_argument("pais", help="código ISO de dos letras, para el nombre del archivo")
    a = ap.parse_args()

    gdal.SetConfigOption("OSM_CONFIG_FILE", osmconf())
    ds = ogr.Open(str(a.pbf))
    filas = set()
    for capa in ("points", "multipolygons"):
        lyr = ds.GetLayerByName(capa)
        lyr.SetAttributeFilter("name IS NOT NULL AND (place IS NOT NULL OR \"natural\" IS NOT NULL)")
        for feat in lyr:
            clase = PLACES.get(feat.GetField("place") or "") or NATURAL.get(feat.GetField("natural") or "")
            if not clase:
                continue
            g = feat.GetGeometryRef()
            if g is None:
                continue
            p = g if capa == "points" else g.PointOnSurface()
            if p is None or p.IsEmpty():
                continue
            nombres = [feat.GetField("name")]
            for campo in ("name_es", "alt_name", "official_name"):  # GDAL cambia «:» por «_»
                v = feat.GetField(campo)
                if v:
                    nombres += [s.strip() for s in v.split(";")]
            nombres = list(dict.fromkeys(n for n in nombres if n and "\t" not in n))
            filas.add((nombres[0], "|".join(nombres[1:]), round(p.GetX(), 5), round(p.GetY(), 5), clase))
    destino = Path(__file__).resolve().parents[1] / "superterritorio" / "nomenclator" / f"{a.pais.upper()}-osm.tsv.gz"
    with gzip.open(destino, "wt", encoding="utf-8", compresslevel=9) as f:
        f.write("nombre\totros\tlon\tlat\tclase\n")
        for fila in sorted(filas):
            f.write("\t".join(map(str, fila)) + "\n")
    print(f"{len(filas)} lugares → {destino} ({destino.stat().st_size / 1e6:.1f} MB)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
