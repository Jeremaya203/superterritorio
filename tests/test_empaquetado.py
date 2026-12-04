"""El paquete trae todo lo que necesita para funcionar sin conexión."""

import hashlib
from pathlib import Path

import superterritorio

RAIZ = Path(superterritorio.__file__).parent

SUMAS = {
    "ch_PP-OCRv5_det_mobile.onnx": "4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae",
    "latin_PP-OCRv5_rec_mobile.onnx": "b20bd37c168a570f583afbc8cd7925603890efbcdc000a59e22c269d160b5f5a",
    "ch_ppocr_mobile_v2.0_cls_mobile.onnx": "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
}


def test_modelos_ocr_incluidos_y_sin_alterar():
    for nombre, suma in SUMAS.items():
        ruta = RAIZ / "modelos" / nombre
        assert hashlib.sha256(ruta.read_bytes()).hexdigest() == suma, nombre
    assert (RAIZ / "modelos" / "LICENSE-Apache-2.0.txt").exists()


def test_ocr_usa_los_modelos_incluidos():
    import inspect

    from superterritorio import ocr

    fuente = inspect.getsource(ocr._motor_rapidocr)
    for clave in ("Det.model_path", "Rec.model_path", "Cls.model_path"):
        assert clave in fuente


def test_nomenclator_incluido(monkeypatch, tmp_path):
    from superterritorio import toponimos

    monkeypatch.setenv("SUPERTERRITORIO_CACHE", str(tmp_path))
    toponimos.nomenclator.cache_clear()

    def sin_red(*a, **k):
        raise AssertionError("intentó descargar")

    monkeypatch.setattr(toponimos.urllib.request, "urlopen", sin_red)
    assert "bogota" in toponimos.nomenclator("CO")
    assert "medellin" in toponimos.nomenclator(None)
    assert not any(tmp_path.iterdir())
