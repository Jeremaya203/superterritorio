# Experimento: VLM pequeño para leer topónimos

Pregunta: ¿un modelo de visión y lenguaje (VLM) pequeño, corriendo en CPU, le da a
`superterritorio` más topónimos con posición y, con eso, más mapas ubicados y con menor error,
sin ubicaciones falsas? Resultados y conclusión en [`docs/experimento-vlm.md`](../../docs/experimento-vlm.md).

Este módulo **no cambia el paquete** `superterritorio`: toma las lecturas guardadas de PP-OCRv5,
les agrega lo que lee el VLM y llama al mismo código de georreferencia
(`ubicar_imagen(img, textos=...)`, o `toponimos.ubicar` en el modo «solo topónimos»).

## Archivos

| Archivo | Qué hace |
|---|---|
| `modelos_vlm.py` | Envoltorios en CPU: Florence-2 (transformers), SmolVLM (transformers), Qwen3-VL 2B (Ollama con `num_gpu=0`) |
| `estrategias.py` | A. `releer`: recortes de cajas del OCR con baja confianza o sin coincidencia en el nomenclátor. B. `descubrir`: el VLM lee mosaicos (2×2 a 3×3) y devuelve texto con caja |
| `correr.py` | `generar` (lecturas del VLM, con caché) y `evaluar` (todas las configuraciones, ambos modos) |
| `resultados/` | `resultados.md` y `resultados.json` de la última evaluación |

## Cómo reproducir

Requisitos: el conjunto de prueba en `datos/prueba/` con las lecturas de OCR en caché
(`herramientas/evaluar.py ... --cache` las crea) y, además de las dependencias del proyecto:

```bash
uv pip install -p .venv --index-url https://download.pytorch.org/whl/cpu \
    --extra-index-url https://pypi.org/simple torch torchvision
uv pip install -p .venv transformers accelerate psutil
ollama pull qwen3-vl:2b-instruct          # solo para Qwen
```

Los pesos quedan fuera del repositorio (`~/.cache/huggingface` y `~/.ollama`).

```bash
# 1) lecturas del VLM (lento; quedan en datos/prueba/cache_vlm/)
.venv/bin/python -m experimentos.vlm.correr generar --modelo florence2-base --estrategia releer
.venv/bin/python -m experimentos.vlm.correr generar --modelo florence2-base --estrategia descubrir
.venv/bin/python -m experimentos.vlm.correr generar --modelo smolvlm-256m  --estrategia releer
.venv/bin/python -m experimentos.vlm.correr generar --modelo qwen3vl-2b    --estrategia releer
.venv/bin/python -m experimentos.vlm.correr generar --modelo qwen3vl-2b    --estrategia descubrir
#    --solo s09 s10 ... para un subconjunto; --gpu (solo Qwen) acelera, pero ese tiempo no se reporta

# 2) evaluación (segundos)
.venv/bin/python -m experimentos.vlm.correr evaluar
```

Variables: `VLM_HILOS` (hilos de CPU, por defecto todos), `OLLAMA_URL`.

`correr_todo.sh` corre todo en serie (CPU primero, luego GPU). Las lecturas en GPU van a
`datos/prueba/cache_vlm_gpu/` con su tiempo y la VRAM (muestreada en
`/sys/class/drm/card*/device/mem_info_vram_used`); `evaluar` las usa como réplica (`…@gpu`) y,
donde no hay corrida en CPU, como lectura principal. Para Florence y SmolVLM en una GPU AMD hace
falta PyTorch para ROCm en un entorno aparte (no en `.venv`, que tiene la versión CPU):

```bash
uv venv -p 3.12 ~/.cache/superterritorio-vlm/venv-rocm
uv pip install -p ~/.cache/superterritorio-vlm/venv-rocm --index-url https://download.pytorch.org/whl/rocm7.2 \
    "torch==2.14.1+rocm7.2" torchvision triton-rocm
uv pip install -p ~/.cache/superterritorio-vlm/venv-rocm transformers accelerate psutil numpy pillow pyproj pypdfium2 rapidocr onnxruntime
PYTHONPATH=. ~/.cache/superterritorio-vlm/venv-rocm/bin/python -m experimentos.vlm.correr generar \
    --modelo florence2-base --estrategia descubrir --gpu --solo s09 s10 s11 o01 o02 o03 o04 o05
```

Si queda instalado también el paquete `triton` (el de CUDA) junto a `triton-rocm`, PyTorch falla
al importar: hay que desinstalar `triton` y los paquetes `nvidia-*`.

## Decisiones que conviene saber

- Lo que agrega el VLM entra **solo si coincide con el nomenclátor** y no repite un nombre que
  el OCR ya leyó (el del OCR va primero y gana). Con confianza fija 0,8 (el VLM no da una
  calibrada). Así no puede interferir con la lectura de la cuadrícula.
- `releer` revisa a lo sumo 80 recortes por mapa (los de letra más alta primero) y amplía los
  recortes a 48 px de alto.
- Qwen3-VL con temperatura 0 entra en bucle repitiendo la misma caja; se usan los parámetros de
  muestreo recomendados por Qwen, penalización de repetición 1,15 y semilla fija.
- Ubicación falsa: error mediano > 5 km o centro estimado fuera de la huella verdadera de la imagen.
- Ningún umbral se ajustó mirando los resultados de este experimento (ver el documento).
