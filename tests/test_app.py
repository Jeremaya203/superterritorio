"""Interfaz local: servidor en un hilo, subir un mapa dibujado, leer el resultado y descargar."""

import io
import json
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile

import pytest

from superterritorio.app.servidor import Almacen, crear_servidor, leer_multipart, nombre_seguro

from test_extremo import _dibujar


@pytest.fixture
def servidor(tmp_path):
    alm = Almacen(tmp_path / "sesion")
    srv = crear_servidor(0, alm)
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def _pedir(url, datos=None, cabeceras=None, metodo=None):
    req = urllib.request.Request(url, data=datos, headers=cabeceras or {}, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def _multipart(campos: dict, archivo: tuple[str, bytes]) -> tuple[bytes, str]:
    limite = uuid.uuid4().hex
    partes = []
    for k, v in campos.items():
        partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    nombre, datos = archivo
    partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="mapa"; filename="{nombre}"\r\n'
                  "Content-Type: application/octet-stream\r\n\r\n".encode() + datos + b"\r\n")
    partes.append(f"--{limite}--\r\n".encode())
    return b"".join(partes), f"multipart/form-data; boundary={limite}"


def _subir(base, nombre, datos, **campos):
    cuerpo, tipo = _multipart(campos, (nombre, datos))
    return _pedir(f"{base}/api/ubicar", cuerpo, {"Content-Type": tipo})


def _esperar(base, id_, limite=180):
    t0 = time.time()
    while time.time() - t0 < limite:
        _, _, cuerpo = _pedir(f"{base}/api/trabajo/{id_}")
        j = json.loads(cuerpo)
        if j["etapa"] in ("listo", "error"):
            return j
        time.sleep(0.2)
    raise TimeoutError


def test_pagina_y_estaticos(servidor):
    codigo, cab, cuerpo = _pedir(f"{servidor}/")
    assert codigo == 200 and b"Pega un mapa" in cuerpo
    assert "default-src 'self'" in cab["Content-Security-Policy"]
    for ruta in ("estilo.css", "app.js", "tokens.css", "logo.svg", "leaflet/leaflet.js",
                 "fuentes/dm-sans-latin-opsz-normal.woff2", "fuentes/OFL-dm-sans.txt"):
        assert _pedir(f"{servidor}/estatico/{ruta}")[0] == 200, ruta


@pytest.mark.parametrize("ruta", [
    "/estatico/../servidor.py", "/estatico/%2e%2e/servidor.py", "/estatico/..%2Fservidor.py",
    "/estatico/.hidden", "/api/resultado/" + "0" * 32 + "/x.json", "/api/interno/abc/vista.jpg",
])
def test_rutas_peligrosas(servidor, ruta):
    assert _pedir(servidor + ruta)[0] in (400, 404)


def test_host_ajeno_rechazado(servidor):
    """Protección contra DNS rebinding: otro Host no se atiende."""
    assert _pedir(f"{servidor}/", cabeceras={"Host": "malo.example:80"})[0] == 403


def test_origen_ajeno_rechazado(servidor):
    cuerpo, tipo = _multipart({}, ("m.png", b"x"))
    codigo, _, _ = _pedir(f"{servidor}/api/ubicar", cuerpo, {"Content-Type": tipo, "Origin": "https://malo.example"})
    assert codigo == 403


def test_rechazos_de_subida(servidor):
    assert _subir(servidor, "virus.exe", b"MZ")[0] == 400
    codigo, _, cuerpo = _subir(servidor, "m.png", b"\x89PNG", crs="NO-ES-UN-CRS")
    assert codigo == 400 and "sistema de coordenadas" in json.loads(cuerpo)["error"]
    assert _subir(servidor, "m.png", b"\x89PNG", pais="Colombia")[0] == 400


def test_archivo_que_no_es_imagen(servidor):
    codigo, _, cuerpo = _subir(servidor, "falso.png", b"esto no es una imagen")
    assert codigo == 202
    j = _esperar(servidor, json.loads(cuerpo)["id"])
    assert j["etapa"] == "error" and "imagen" in j["error"]


def test_nombre_seguro():
    assert nombre_seguro("../../etc/passwd.png") == ("passwd", ".png")
    assert nombre_seguro("C:\\Users\\x\\Mapa de Bogotá (1).JPG") == ("Mapa-de-Bogotá-1", ".jpg")
    assert nombre_seguro("....png")[0] == "mapa"


def test_multipart_binario():
    datos = bytes(range(256)) * 10 + b"\r\n--no-es-el-limite\r\n"
    cuerpo, tipo = _multipart({"pais": "CO"}, ("ñandú.png", datos))
    campos = leer_multipart(cuerpo, tipo)
    assert campos["mapa"] == ("ñandú.png", datos)
    assert campos["pais"] == (None, b"CO")


@pytest.mark.ocr
def test_ubicar_de_punta_a_punta(servidor, tmp_path):
    mapa = tmp_path / "mapa.png"
    _dibujar(mapa)
    codigo, _, cuerpo = _subir(servidor, "../../mapa.png", mapa.read_bytes(), sin_toponimos="1")
    assert codigo == 202
    j = _esperar(servidor, json.loads(cuerpo)["id"])
    assert j["etapa"] == "listo", j.get("error")
    r = j["resultado"]
    assert r["estado"] == "ubicado" and r["metodo"] == "cuadricula-geografica"
    assert r["crs"] == "EPSG:4686" and r["error_medio_m"] < 1000
    assert r["usados"] >= 6
    usados = [p for p in r["puntos"] if p["usado"]]
    assert all(-74.6 < p["lon"] < -73.4 and 3.9 < p["lat"] < 5.1 for p in usados)

    # superposición en Web Mercator: límites cercanos a la extensión dibujada (con el margen)
    (s, o), (n, e) = r["superposicion"]["limites"]
    assert -74.7 < o < -74.5 and -73.5 < e < -73.3 and 3.8 < s < 4.0 and 5.0 < n < 5.2
    codigo, cab, png = _pedir(servidor + r["superposicion"]["url"])
    assert codigo == 200 and cab["Content-Type"] == "image/png" and png.startswith(b"\x89PNG")

    nombres = {a["nombre"] for a in r["archivos"]}
    assert {"mapa.png", "mapa.pgw", "mapa.prj", "mapa.png.aux.xml", "mapa.png.points",
            "mapa.json", "mapa.html"} <= nombres
    codigo, cab, pgw = _pedir(servidor + next(a["url"] for a in r["archivos"] if a["nombre"] == "mapa.pgw"))
    assert codigo == 200 and "attachment" in cab["Content-Disposition"] and len(pgw.split()) == 6

    codigo, cab, zbytes = _pedir(servidor + r["zip"])
    assert codigo == 200 and cab["Content-Type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
        assert set(z.namelist()) == nombres
        assert json.loads(z.read("mapa.json"))["estado"] == "ubicado"

    # nombres peligrosos dentro de un trabajo real
    base = f"{servidor}/api/resultado/{j['id']}/"
    for malo in ("..%2F..%2Fetc%2Fpasswd", "%2Fetc%2Fpasswd", "..", ".mapa.json", "mapa.json%00.png"):
        assert _pedir(base + malo)[0] == 404, malo
