# Modelos de OCR incluidos

Estos archivos son modelos de [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)
(copyright de Baidu y de los titulares de PaddleOCR) en formato ONNX, tal como los
distribuye [RapidOCR](https://github.com/RapidAI/RapidOCR) v3.10.0. Se redistribuyen sin
modificar bajo la licencia Apache 2.0 (`LICENSE-Apache-2.0.txt`). La procedencia y las
condiciones de redistribución están en `MODEL_LICENSES-RapidOCR.md`.

| Archivo | Qué hace | SHA-256 |
|---|---|---|
| `ch_PP-OCRv5_det_mobile.onnx` | Detector de texto PP-OCRv5 (móvil) | `4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae` |
| `latin_PP-OCRv5_rec_mobile.onnx` | Reconocedor PP-OCRv5 para escrituras latinas (incluye español) | `b20bd37c168a570f583afbc8cd7925603890efbcdc000a59e22c269d160b5f5a` |
| `ch_ppocr_mobile_v2.0_cls_mobile.onnx` | Clasificador de orientación de línea | `e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c` |

Se incluyen para que superterritorio funcione sin conexión desde la instalación: no
descarga modelos de ningún servidor.
