"""Envoltorios uniformes para los modelos de visión y lenguaje (VLM) del experimento.

Cada modelo ofrece, si puede:
- ``leer(img)``: transcribe el texto de un recorte pequeño (estrategia A, «releer»).
- ``ubicar_nombres(img)``: lista de (texto, (x0, y0, x1, y1)) en píxeles del mosaico
  (estrategia B, «descubrir»). Sin posición un nombre no sirve para georreferenciar.

Todo corre en CPU: es lo que tendrá la mayoría de quienes usen superterritorio.
Nada de esto lo importa el paquete ``superterritorio``.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import threading
import time
import urllib.request

import numpy as np
from PIL import Image

HILOS = int(os.environ.get("VLM_HILOS", os.cpu_count() or 4))


# --------------------------------------------------------------------------- Florence-2
class Florence2:
    """Florence-2 (Microsoft, MIT) con la implementación nativa de transformers."""

    def __init__(self, tamano: str = "base", gpu: bool = False):
        import torch
        from transformers import AutoProcessor, Florence2ForConditionalGeneration

        torch.set_num_threads(HILOS)
        self.torch = torch
        self.nombre = f"florence2-{tamano}"
        repo = f"florence-community/Florence-2-{tamano}"
        self.disp = "cuda" if gpu else "cpu"  # ROCm se expone como «cuda» en PyTorch
        self.modelo = Florence2ForConditionalGeneration.from_pretrained(repo, dtype=torch.float32).eval().to(self.disp)
        self.proc = AutoProcessor.from_pretrained(repo)

    def _generar(self, tarea: str, img: Image.Image, max_tokens: int):
        entrada = self.proc(text=tarea, images=img, return_tensors="pt").to(self.disp)
        with self.torch.inference_mode():
            salida = self.modelo.generate(**entrada, max_new_tokens=max_tokens, num_beams=3, do_sample=False)
        texto = self.proc.batch_decode(salida, skip_special_tokens=False)[0]
        return self.proc.post_process_generation(texto, task=tarea, image_size=img.size)[tarea]

    def leer(self, img: Image.Image) -> str:
        return str(self._generar("<OCR>", img, 40)).strip()

    def ubicar_nombres(self, img: Image.Image) -> list[tuple[str, tuple[float, float, float, float]]]:
        r = self._generar("<OCR_WITH_REGION>", img, 1024)
        out = []
        for quad, etiqueta in zip(r.get("quad_boxes", []), r.get("labels", [])):
            xs, ys = quad[0::2], quad[1::2]
            texto = etiqueta.replace("</s>", "").replace("<s>", "").strip()
            if texto:
                out.append((texto, (min(xs), min(ys), max(xs), max(ys))))
        return out


# --------------------------------------------------------------------------- SmolVLM
class SmolVLM:
    """SmolVLM (Hugging Face, Apache-2.0). No devuelve cajas: solo sirve para releer."""

    def __init__(self, tamano: str = "256M", gpu: bool = False):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        torch.set_num_threads(HILOS)
        self.torch = torch
        self.nombre = f"smolvlm-{tamano.lower()}"
        repo = f"HuggingFaceTB/SmolVLM-{tamano}-Instruct"
        # recortes pequeños: sin partir la imagen en sub-imágenes (si no, cada recorte cuesta ~17 s)
        self.proc = AutoProcessor.from_pretrained(repo, do_image_splitting=False)
        self.disp = "cuda" if gpu else "cpu"
        self.modelo = AutoModelForImageTextToText.from_pretrained(repo, dtype=torch.float32).eval().to(self.disp)

    def leer(self, img: Image.Image) -> str:
        msgs = [{"role": "user", "content": [
            {"type": "image"},
            {"type": "text", "text": "Transcribe exactly the text in this image. Answer with the text only."}]}]
        prompt = self.proc.apply_chat_template(msgs, add_generation_prompt=True)
        entrada = self.proc(text=prompt, images=[img], return_tensors="pt").to(self.disp)
        with self.torch.inference_mode():
            salida = self.modelo.generate(**entrada, max_new_tokens=24, do_sample=False)
        texto = self.proc.batch_decode(salida[:, entrada["input_ids"].shape[1]:], skip_special_tokens=True)[0]
        return texto.strip().splitlines()[0] if texto.strip() else ""

    def ubicar_nombres(self, img):  # pragma: no cover - no aplica
        raise NotImplementedError("SmolVLM no da posiciones: sin cajas no sirve para «descubrir».")


# --------------------------------------------------------------------------- Qwen3-VL (Ollama)
class QwenOllama:
    """Qwen3-VL 2B Instruct (Alibaba, Apache-2.0) servido por Ollama, forzado a CPU (num_gpu=0)."""

    URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")

    def __init__(self, etiqueta: str = "qwen3-vl:2b-instruct", gpu: bool = False):
        self.etiqueta = etiqueta
        self.gpu = gpu
        self.nombre = "qwen3vl-2b"
        self.rss_max = 0
        self.ps = None
        self._llamar("Hi", None, 1)  # carga el modelo antes de medir
        # qué parte del modelo quedó en la GPU, según Ollama (size_vram / size)
        self.ps = [{k: m.get(k) for k in ("name", "size", "size_vram", "context_length")}
                   for m in json.load(urllib.request.urlopen(f"{self.URL}/api/ps")).get("models", [])]

    def _post(self, ruta, cuerpo):
        req = urllib.request.Request(f"{self.URL}{ruta}", json.dumps(cuerpo).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=3600) as r:
            return json.load(r)

    def _llamar(self, prompt: str, img: Image.Image | None, max_tokens: int) -> str:
        cuerpo = {"model": self.etiqueta, "prompt": prompt, "stream": False, "think": False,
                  "keep_alive": "30m",
                  # temperatura 0 hace que el 2B entre en bucle repitiendo la misma caja; se usan los
                  # parámetros recomendados por Qwen con penalización de repetición y semilla fija
                  "options": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.15,
                              "repeat_last_n": 256, "num_ctx": 8192, "num_predict": max_tokens, "seed": 0,
                              **({} if self.gpu else {"num_gpu": 0}), "num_thread": HILOS}}
        if img is not None:
            b = io.BytesIO()
            img.save(b, format="PNG")
            cuerpo["images"] = [base64.b64encode(b.getvalue()).decode()]
        vigia = _VigiaRSS("llama")  # «ollama» y su proceso de inferencia «llama-server»
        vigia.start()
        try:
            return self._post("/api/generate", cuerpo)["response"]
        finally:
            vigia.parar()
            self.rss_max = max(self.rss_max, vigia.maximo)

    def leer(self, img: Image.Image) -> str:
        r = self._llamar("Transcribe exactly the text in this image. Answer with the text only.", img, 24)
        return r.strip().splitlines()[0] if r.strip() else ""

    def ubicar_nombres(self, img: Image.Image):
        # el aviso de «spotting» con el que se entrenó Qwen-VL; el filtro de nombres lo hace el nomenclátor
        prompt = ('Spotting all the text in the image with line-level, and output in JSON format as '
                  '[{"bbox_2d": [x1, y1, x2, y2], "text_content": "..."}].')
        r = self._llamar(prompt, img, 1024)
        ancho, alto = img.size
        out = []
        # Qwen3-VL da coordenadas relativas en 0–1000
        for m in re.finditer(r'"bbox_2d"\s*:\s*\[\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\]'
                             r'\s*,\s*"(?:text_content|label)"\s*:\s*"([^"]*)"', r):
            x0, y0, x1, y1 = (float(m.group(k)) for k in range(1, 5))
            out.append((m.group(5).strip(), (x0 / 1000 * ancho, y0 / 1000 * alto,
                                             x1 / 1000 * ancho, y1 / 1000 * alto)))
        return out


class _VigiaRSS(threading.Thread):
    """Muestrea la memoria residente de los procesos de Ollama mientras dura una llamada."""

    def __init__(self, patron: str):
        super().__init__(daemon=True)
        self.patron, self.maximo, self._fin = patron, 0, threading.Event()

    def run(self):
        import psutil

        while not self._fin.is_set():
            total = 0
            for p in psutil.process_iter(["name", "cmdline", "memory_info"]):
                try:
                    if self.patron in (p.info["name"] or "") and p.info["memory_info"]:
                        total += p.info["memory_info"].rss
                except (psutil.Error, TypeError):
                    pass
            self.maximo = max(self.maximo, total)
            time.sleep(0.5)

    def parar(self):
        self._fin.set()
        self.join()


def descargar_ollama():
    """Saca de memoria los modelos de Ollama (para medir la VRAM en reposo)."""
    url = QwenOllama.URL
    try:
        modelos = json.load(urllib.request.urlopen(f"{url}/api/ps", timeout=5)).get("models", [])
    except OSError:
        return
    for m in modelos:
        req = urllib.request.Request(f"{url}/api/generate", json.dumps({"model": m["name"], "keep_alive": 0}).encode(),
                                     {"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=60).read()
    time.sleep(3)


class VigiaVRAM(threading.Thread):
    """Muestrea la VRAM usada cada 0,25 s durante toda una corrida."""

    def __init__(self):
        super().__init__(daemon=True)
        self.base = vram_usada()
        self.maximo, self._fin = self.base, threading.Event()

    def run(self):
        while not self._fin.is_set():
            self.maximo = max(self.maximo, vram_usada())
            time.sleep(0.25)

    def parar(self):
        self._fin.set()
        self.join()


def vram_usada() -> int:
    """Bytes de VRAM en uso en la tarjeta AMD (amdgpu, sysfs); 0 si no hay."""
    import glob

    total = 0
    for f in glob.glob("/sys/class/drm/card*/device/mem_info_vram_used"):
        try:
            total += int(open(f).read())
        except OSError:
            pass
    return total


def cargar(nombre: str, gpu: bool = False):
    if nombre == "florence2-base":
        return Florence2("base", gpu)
    if nombre == "florence2-large":
        return Florence2("large", gpu)
    if nombre == "smolvlm-256m":
        return SmolVLM("256M", gpu)
    if nombre == "smolvlm-500m":
        return SmolVLM("500M", gpu)
    if nombre == "qwen3vl-2b":
        return QwenOllama(gpu=gpu)
    raise ValueError(f"Modelo desconocido: {nombre}")


def a_pil(img: np.ndarray) -> Image.Image:
    return Image.fromarray(np.ascontiguousarray(img)).convert("RGB")
