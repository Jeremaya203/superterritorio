"""Plugin de QGIS: lógica pura (sin Qt) y, si `qgis` es importable, la carga del paquete.

La prueba real dentro de QGIS está en qgis_plugin/pruebas/probar_en_qgis.py.
"""

from __future__ import annotations

import importlib.util
import json
import os
import stat
import sys
import zipfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "qgis_plugin"))

from superterritorio_qgis import nucleo  # noqa: E402  (no importa Qt)

HAY_QGIS = importlib.util.find_spec("qgis") is not None


def _ejecutable(ruta: Path) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("#!/bin/sh\n")
    ruta.chmod(ruta.stat().st_mode | stat.S_IXUSR)
    return ruta


# --- Localizar ejecutable --------------------------------------------------------

def test_localizar_prefiere_el_ajuste(tmp_path):
    propio = _ejecutable(tmp_path / "propio" / "superterritorio")
    _ejecutable(tmp_path / "bin" / "superterritorio")
    assert nucleo.localizar_ejecutable(str(propio), path=str(tmp_path / "bin"), home=tmp_path) == str(propio)


def test_localizar_en_path_si_el_ajuste_no_sirve(tmp_path):
    en_path = _ejecutable(tmp_path / "bin" / "superterritorio")
    assert nucleo.localizar_ejecutable(str(tmp_path / "no-existe"), path=str(tmp_path / "bin"),
                                       home=tmp_path / "casa") == str(en_path)


def test_localizar_en_local_bin_de_pipx(tmp_path):
    pipx = _ejecutable(tmp_path / ".local" / "bin" / "superterritorio")
    assert nucleo.localizar_ejecutable(None, path=str(tmp_path / "vacio"), home=tmp_path) == str(pipx)


def test_localizar_sin_resultado(tmp_path):
    assert nucleo.localizar_ejecutable("", path=str(tmp_path), home=tmp_path) is None


@pytest.mark.skipif(os.name == "nt", reason="permisos POSIX")
def test_un_archivo_sin_permiso_de_ejecucion_no_cuenta(tmp_path):
    f = tmp_path / ".local" / "bin" / "superterritorio"
    f.parent.mkdir(parents=True)
    f.write_text("")
    assert nucleo.localizar_ejecutable(None, path="", home=tmp_path) is None


def test_entorno_limpio_quita_el_python_de_qgis():
    env = nucleo.entorno_limpio({"PATH": "/usr/bin", "PYTHONPATH": "/qgis/python", "PYTHONHOME": "/qgis"})
    assert env["PATH"] == "/usr/bin"
    assert "PYTHONPATH" not in env and "PYTHONHOME" not in env
    assert env["PYTHONIOENCODING"] == "utf-8"


# --- Construir comando -----------------------------------------------------------

def test_comando_minimo():
    cmd = nucleo.construir_comando("/x/superterritorio", "/m/mapa.png", "/s")
    assert cmd == ["/x/superterritorio", "ubicar", "/m/mapa.png", "-o", "/s", "--json"]


def test_comando_con_opciones():
    o = nucleo.Opciones(pais=" co ", crs="9377", sin_toponimos=True, pagina=3, dpi=300)
    cmd = nucleo.construir_comando("st", "mapa.jpg", "s", o)
    assert cmd[cmd.index("--pais") + 1] == "CO"
    assert cmd[cmd.index("--crs") + 1] == "EPSG:9377"
    assert "--sin-toponimos" in cmd
    assert "--pagina" not in cmd and "--dpi" not in cmd  # solo para PDF


def test_comando_pdf_lleva_pagina_y_dpi():
    cmd = nucleo.construir_comando("st", "atlas.PDF", "s", nucleo.Opciones(pagina=2, dpi=250))
    assert cmd[-4:] == ["--pagina", "2", "--dpi", "250"]


def test_ruta_de_capa_gdal():
    assert nucleo.ruta_de_capa("/d/mapa.tif|layername=x") == "/d/mapa.tif"
    assert nucleo.admitido("a.JPG") and nucleo.admitido("b.pdf") and not nucleo.admitido("c.shp")
    assert nucleo.carpeta_salida_por_defecto("/d/mapa.png") == Path("/d/superterritorio")


# --- Interpretar la salida -------------------------------------------------------

UBICADO = {
    "estado": "ubicado", "metodo": "cuadricula-geografica", "crs": "EPSG:4267",
    "geotransform": [-122.4, 3e-5, 0.0, 37.9, 0.0, -2.5e-5],
    "puntos": [
        {"columna": 100, "fila": 50, "eje": "X", "valor_mapa": -122.375, "origen": "122°22'30\"",
         "usado": True, "residuo": -1.5, "motivo": ""},
        {"columna": 10, "fila": 20, "eje": None, "valor_mapa": [-74.08, 4.6], "origen": "Bogotá",
         "usado": False, "residuo": None, "motivo": "fuera del ajuste"},
    ],
    "error_medio_m": 4.12, "motivos": ["Sistema de coordenadas: EPSG:4267 (NAD27)."],
    "ancho": 4000, "alto": 6000, "textos_leidos": 300, "segundos": 18.2,
    "archivos": ["/s/u07.json", "/s/u07.jgw", "/s/u07.jpg.points", "/s/u07.html"], "entrada": "/m/u07.jpg",
}


def test_interpretar_ubicado_aunque_haya_ruido_en_stdout():
    stdout = "Cargando modelo…\n" + json.dumps(UBICADO, ensure_ascii=False) + "\n"
    r = nucleo.interpretar_salida(stdout, 0)
    assert r.ubicado and r.crs == "EPSG:4267" and r.codigo == 0
    assert r.archivo(".points") == "/s/u07.jpg.points" and r.archivo(".html") == "/s/u07.html"
    assert r.puntos[0].residuo_m == 1.5 and r.puntos[0].usado
    assert r.puntos[1].valor == "-74.08000, 4.60000" and r.puntos[1].motivo == "fuera del ajuste"
    filas = dict(nucleo.resumen(r))
    assert filas["Error medio"] == "4,1 m" and filas["Puntos"] == "1 usados, 1 descartados"


def test_interpretar_abstencion_y_sugerencias():
    d = {"estado": "abstencion", "motivos": ["Coordenadas planas sin sistema. Indica el sistema con --crs."]}
    r = nucleo.interpretar_salida(json.dumps(d), 2)
    assert r.estado == "abstencion" and not r.ubicado
    s = " ".join(nucleo.sugerencias(r, nucleo.Opciones(), "plano.pdf"))
    assert "CRS" in s and "país" in s and "dpi" in s


def test_interpretar_salida_ilegible():
    r = nucleo.interpretar_salida("", 1, "Traceback …\nValueError: algo")
    assert r.estado == "error" and "ValueError: algo" in r.motivos


def test_interpretar_cli_viejo_sin_json():
    r = nucleo.interpretar_salida("", 2, "superterritorio: error: unrecognized arguments: --json")
    assert r.estado == "error" and "pipx upgrade" in r.motivos[0]


def test_extension_y_pixel_a_mapa():
    gt = (1000.0, 2.0, 0.0, 5000.0, 0.0, -2.0)
    assert nucleo.pixel_a_mapa(gt, 10, 10) == (1020.0, 4980.0)
    assert nucleo.extension(gt, 100, 50) == (1000.0, 4900.0, 1200.0, 5000.0)


def test_preparar_imagen_copia_junto_al_world_file(tmp_path):
    mapa = tmp_path / "m" / "hoja.jpg"
    mapa.parent.mkdir()
    mapa.write_bytes(b"jpg")
    salida = tmp_path / "s"
    salida.mkdir()
    r = nucleo.desde_dict(UBICADO)
    assert nucleo.preparar_imagen(r, mapa, salida) == salida / "hoja.jpg"
    assert (salida / "hoja.jpg").read_bytes() == b"jpg"
    assert nucleo.preparar_imagen(r, mapa, mapa.parent) == mapa  # misma carpeta: no copia


def test_preparar_imagen_pdf_usa_el_png_del_cli(tmp_path):
    r = nucleo.desde_dict({**UBICADO, "archivos": [str(tmp_path / "atlas.png"), str(tmp_path / "atlas.pgw")]})
    assert nucleo.preparar_imagen(r, tmp_path / "atlas.pdf", tmp_path) == tmp_path / "atlas.png"


# --- CLI --json ------------------------------------------------------------------

def test_cli_json_mapa_inexistente(capsys, tmp_path):
    pytest.importorskip("pyproj")  # el Python de QGIS no trae las dependencias del núcleo
    from superterritorio.cli import main

    assert main(["ubicar", str(tmp_path / "no.png"), "--json"]) == 1
    d = json.loads(capsys.readouterr().out)
    assert d["estado"] == "error"
    assert nucleo.interpretar_salida(json.dumps(d), 1).estado == "error"


# --- Metadatos y empaquetado ----------------------------------------------------

def test_metadata_y_zip(tmp_path):
    import configparser

    meta = configparser.ConfigParser()
    meta.read(RAIZ / "qgis_plugin/superterritorio_qgis/metadata.txt", encoding="utf-8")
    g = meta["general"]
    assert g["qgisMinimumVersion"] == "3.28" and g["qgisMaximumVersion"] == "4.99"
    assert g["license"] == "GPL-2.0-or-later" and g["name"] == "superterritorio"

    spec = importlib.util.spec_from_file_location("empaquetar", RAIZ / "herramientas/empaquetar_plugin.py")
    emp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(emp)
    zipf = emp.empaquetar(tmp_path)
    assert zipf.name == f"superterritorio_qgis-{g['version']}.zip"
    nombres = zipfile.ZipFile(zipf).namelist()
    assert "superterritorio_qgis/metadata.txt" in nombres and "superterritorio_qgis/LICENSE" in nombres
    assert not any("__pycache__" in n for n in nombres)


# --- Con QGIS --------------------------------------------------------------------

@pytest.mark.skipif(not HAY_QGIS, reason="qgis no es importable en este Python")
def test_el_plugin_importa_con_qgis():
    from superterritorio_qgis import capas, panel, plugin, tarea  # noqa: F401

    assert callable(plugin.SuperterritorioPlugin)
