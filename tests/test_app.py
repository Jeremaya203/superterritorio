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

import numpy as np

from superterritorio.app.servidor import Almacen, crear_servidor, leer_multipart, nombre_seguro, publicar
from superterritorio.ubicar import ubicar_imagen

from test_extremo import _dibujar


@pytest.fixture
def sesion(tmp_path):
    alm = Almacen(tmp_path / "sesion")
    srv = crear_servidor(0, alm)
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", alm
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def servidor(sesion):
    return sesion[0]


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


def test_host_de_tunel_solo_si_se_permite(tmp_path):
    """Con --permitir-host se atiende ese nombre (y su origen HTTPS); los demás siguen fuera."""
    import threading

    srv = crear_servidor(0, Almacen(tmp_path), hosts_extra=("https://abc.trycloudflare.com/",))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert _pedir(f"{base}/", cabeceras={"Host": "abc.trycloudflare.com"})[0] == 200
        assert _pedir(f"{base}/", cabeceras={"Host": "malo.example"})[0] == 403
        cuerpo, tipo = _multipart({}, ("m.png", b"x"))
        cab = {"Content-Type": tipo, "Host": "abc.trycloudflare.com"}
        assert _pedir(f"{base}/api/ubicar", cuerpo, {**cab, "Origin": "http://abc.trycloudflare.com"})[0] == 403
        assert _pedir(f"{base}/api/ubicar", cuerpo, {**cab, "Origin": "https://abc.trycloudflare.com"})[0] != 403
    finally:
        srv.shutdown()
        srv.server_close()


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
            "mapa.json", "mapa.html", "mapa-georreferenciado.tif"} <= nombres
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


# ------------------------------------------------- volver a ubicar con ayuda humana

def _reubicar(base, id_, datos, **cab):
    cuerpo = datos if isinstance(datos, bytes) else json.dumps(datos).encode()
    return _pedir(f"{base}/api/reubicar/{id_}", cuerpo, {"Content-Type": "application/json", **cab})


def _trabajo_listo(alm, tmp_path):
    """Un trabajo terminado sin pasar por el OCR: imagen en blanco y ningún texto leído."""
    t = alm.nuevo("blanco.png")
    entrada = t.carpeta / "blanco.png"
    img = np.full((200, 300, 3), 255, np.uint8)
    from PIL import Image

    Image.fromarray(img).save(entrada)
    np.save(t.carpeta / "interno" / "imagen.npy", img)
    t.entrada, t.textos = entrada, []
    t.op = {"pais": None, "crs": None, "pagina": 1, "dpi": 200, "toponimos": False, "ocr": "pp-ocrv5"}
    t.resultado = publicar(t, ubicar_imagen(img, textos=[], usar_toponimos=False), img)
    t.etapa = "listo"
    return t


@pytest.mark.parametrize("datos, palabra", [
    ({"escala": 50}, "escala"), ({"escala": "25000"}, "escala"), ({"escala": True}, "escala"),
    ({"escala": 60_000_000}, "escala"), ({"datum": "no-es-un-datum"}, "datum"),
    ({"datum": "EPSG:32618"}, "datum"),  # plano, no geográfico
    ({"crs": "NO-ES-UN-CRS"}, "sistema"), ({"pais": "Colombia"}, "país"),
    ({"excluir": [["a", 1]]}, "descartar"), ({"excluir": [["a", "x", 2]]}, "descartar"),
    ({"excluir": [["a", 1, 2]] * 501}, "excluir"), ({"otra": 1}, "desconocido"), ([1, 2], "objeto"),
])
def test_reubicar_valida(sesion, tmp_path, datos, palabra):
    base, alm = sesion
    t = _trabajo_listo(alm, tmp_path)
    codigo, _, cuerpo = _reubicar(base, t.id, datos)
    assert codigo == 400, datos
    assert palabra in json.loads(cuerpo)["error"]


def test_reubicar_rechazos_de_ruta_y_origen(sesion, tmp_path):
    base, alm = sesion
    t = _trabajo_listo(alm, tmp_path)
    assert _reubicar(base, "0" * 32, {})[0] == 404
    for malo in ("..%2F..%2Fetc", "../" + t.id, t.id + "/..", "%2e%2e"):
        assert _reubicar(base, malo, {})[0] == 404, malo
    assert _reubicar(base, t.id, {"escala": 25000}, Origin="https://malo.example")[0] == 403
    assert _reubicar(base, t.id, {"escala": 25000}, Host="malo.example:80")[0] == 403
    codigo, _, _ = _pedir(f"{base}/api/reubicar/{t.id}", b"escala=25000",
                          {"Content-Type": "application/x-www-form-urlencoded"})
    assert codigo == 415
    assert _reubicar(base, t.id, b"{no es json")[0] == 400


def test_reubicar_sin_ocr_y_en_paralelo(sesion, tmp_path):
    """Una abstención se puede volver a intentar; varios recálculos del mismo trabajo no se pisan."""
    base, alm = sesion
    t = _trabajo_listo(alm, tmp_path)
    codigos = []

    def uno(n):
        codigos.append(_reubicar(base, t.id, {"escala": 1000 * n, "excluir": [["x", n, n]]})[0])

    hilos = [threading.Thread(target=uno, args=(n,)) for n in range(1, 7)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert codigos == [200] * 6
    codigo, _, cuerpo = _pedir(f"{base}/api/trabajo/{t.id}")
    r = json.loads(cuerpo)["resultado"]
    assert r["estado"] == "abstencion" and r["escala"] == t.ayuda["escala"]
    assert {a["nombre"] for a in r["archivos"]} == {"blanco.json", "blanco.html", "blanco.png"}
    assert not (t.carpeta / "salida.nueva").exists() and not (t.carpeta / "salida.vieja").exists()


@pytest.mark.ocr
def test_reubicar_con_escala_y_descartes(servidor, tmp_path):
    mapa = tmp_path / "mapa.png"
    _dibujar(mapa)
    _, _, cuerpo = _subir(servidor, "mapa.png", mapa.read_bytes(), sin_toponimos="1")
    j = _esperar(servidor, json.loads(cuerpo)["id"])
    r = j["resultado"]
    assert r["estado"] == "ubicado" and r["preguntas"] == ["escala"] and r["indicado"] == []
    assert r["escala"] is None

    # 1) la escala que lee la persona en la leyenda
    codigo, _, cuerpo = _reubicar(servidor, j["id"], {"escala": 500000})
    assert codigo == 200, cuerpo
    r2 = json.loads(cuerpo)["resultado"]
    assert r2["escala"] == 500000 and r2["preguntas"] == [] and r2["aptitud"]
    assert any("1:500 000" in x for x in r2["indicado"])
    assert r2["usados"] == r["usados"] and r2["superposicion"]["url"] != r["superposicion"]["url"]
    _, _, js = _pedir(servidor + next(a["url"] for a in r2["archivos"] if a["nombre"] == "mapa.json"))
    assert json.loads(js)["escala"] == 500000
    _, _, rep = _pedir(servidor + next(a["url"] for a in r2["archivos"] if a["nombre"] == "mapa.html"))
    assert "Indicado por ti" in rep.decode()

    # 2) descartar un punto usado: sale del ajuste y la escala indicada se conserva
    p = next(p for p in r2["puntos"] if p["usado"])
    codigo, _, cuerpo = _reubicar(servidor, j["id"], {"excluir": [[p["texto"], p["col"], p["fila"]]]})
    assert codigo == 200, cuerpo
    r3 = json.loads(cuerpo)["resultado"]
    assert r3["estado"] == "ubicado" and r3["escala"] == 500000
    assert len(r3["puntos"]) == len(r2["puntos"]) - 1
    assert any("1 texto descartado" in x for x in r3["indicado"])
    assert r3["ayuda"]["excluir"] == [[p["texto"], p["col"], p["fila"]]]
    codigo, _, zbytes = _pedir(servidor + r3["zip"])
    with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
        d = json.loads(z.read("mapa.json"))
        assert d["escala"] == 500000 and len(d["puntos"]) == len(r3["puntos"])
        assert any("descartado" in x for x in d["indicado"])
        pts = z.read("mapa.png.points").decode().strip().splitlines()
        assert len(pts) - 2 == r3["usados"]

    # 3) recuperar los descartados
    codigo, _, cuerpo = _reubicar(servidor, j["id"], {"excluir": []})
    assert len(json.loads(cuerpo)["resultado"]["puntos"]) == len(r2["puntos"])


def test_ventana_del_mapa_recorta_las_cartelas():
    """Con cuadrícula, la superposición se limita al marco que rodean los puntos usados;
    con topónimos o pocos puntos, la imagen entera."""
    from superterritorio.app.servidor import ventana_del_mapa
    from superterritorio.modelos import PuntoControl, Resultado

    marco = [PuntoControl(c, f, "X", 0.0, "") for c, f in ((100, 50), (900, 50), (100, 600), (900, 600))]
    cartela = PuntoControl(500, 950, "X", 0.0, "", usado=False)
    r = Resultado("ubicado", "cuadricula-plana", "EPSG:9377", (0, 1, 0, 0, 0, -1), marco + [cartela], 1.0, [])
    c0, c1, f0, f1 = ventana_del_mapa(r, 1000, 1000)
    assert c0 == 80 and c1 == 920 and f0 == 30 and f1 == 620  # la cartela de abajo queda fuera
    r.metodo = "toponimos"
    assert ventana_del_mapa(r, 1000, 1000) == (0.0, 1000.0, 0.0, 1000.0)
