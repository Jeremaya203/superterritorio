# Experimento: ¿un VLM pequeño mejora la ubicación por topónimos? (2026-12-03)

**Respuesta corta: no vale la pena integrarlo.** El mejor resultado (Florence-2-base, estrategia
«descubrir») baja el error en 5 de los 6 mapas sin cuadrícula que ya se ubicaban (entre 6 % y
18 %; en el sexto sube 2 %), pero no rescata ningún mapa y multiplica por 30 a 50 el tiempo en CPU. El único mapa rescatado (o02,
con Qwen3-VL 2B) no se repite al volver a correr el mismo modelo. Ninguna configuración produjo
ubicaciones falsas nuevas.

Código y forma de reproducirlo: [`experimentos/vlm/`](../experimentos/vlm/README.md). Tablas
completas: [`experimentos/vlm/resultados/resultados.md`](../experimentos/vlm/resultados/resultados.md).

## Pregunta

`superterritorio` lee el texto con PP-OCRv5 (unos 13 MB, CPU). Con cuadrícula funciona muy bien;
sin cuadrícula depende de los topónimos, y ahí el error va de cientos de metros a varios
kilómetros, con dos abstenciones en mapas de ciudad (o01, o02). Hipótesis: un modelo de visión y
lenguaje (VLM) que lea lo que el OCR no ve (etiquetas curvas, pegadas a un río, cortadas) da más
coincidencias con el nomenclátor y, con eso, más mapas ubicados y menos error, sin ubicaciones
falsas.

Había margen: en los sintéticos sin cuadrícula el OCR deja sin leer bien entre 3 y 5 de los 16 a
22 nombres dibujados (por ejemplo «Cali», tapado por «Río Cauca» en s10; «Sevila», «grozal»,
«O Ayape»).

## Modelos

Solo modelos con licencia que permite uso comercial, verificada en la ficha oficial.

| Modelo | Licencia | Parámetros | Descarga | Motor | Cajas de texto |
|---|---|---|---|---|---|
| Florence-2-base (Microsoft, `florence-community/Florence-2-base`) | MIT | 0,23 B | 0,46 GB (fp32) | transformers | Sí (`<OCR_WITH_REGION>`) |
| SmolVLM-256M-Instruct (Hugging Face) | Apache-2.0 | 0,26 B | 0,51 GB | transformers | No: solo sirve para releer |
| Qwen3-VL-2B-Instruct (Alibaba), `qwen3-vl:2b-instruct` de Ollama | Apache-2.0 | 2,1 B | 1,9 GB (Q4_K_M) | Ollama | Sí (`bbox_2d`, 0–1000) |

Descartados: **Qwen2.5-VL-3B** (licencia «Qwen Research», no comercial); Florence-2-large (MIT,
0,78 B, 1,5 GB) no se corrió porque el base ya es lento en CPU y la ganancia del base es pequeña.
Además de los pesos, Florence y SmolVLM necesitan PyTorch y transformers (unos 1,3 GB instalados
en CPU; la versión ROCm para GPU AMD ocupa 14 GB).

## Montaje

- **Mismo código de georreferencia.** Se toman las lecturas guardadas de PP-OCRv5 y se les agregan
  los textos del VLM; luego se llama a `ubicar_imagen(img, textos=...)` sin cambios. El paquete
  `superterritorio` no se tocó.
- **Solo entra lo que coincide con el nomenclátor** (misma normalización y filtros que
  `toponimos.py`) y no repite un nombre que el OCR ya leyó; el del OCR va primero y gana.
  Confianza fija 0,8 (el VLM no da una calibrada).
- **A. Releer:** el VLM lee el recorte de cada caja del OCR con confianza < 0,7 o sin coincidencia
  en el nomenclátor (sin números ni coordenadas), hasta 80 por mapa, ampliado a 48 px de alto.
  La posición es la caja del OCR.
- **B. Descubrir:** el VLM lee la imagen en mosaicos solapados (2×2 a 3×3; 4 en los pantallazos,
  6 en los sintéticos, 9 en las hojas USGS) y devuelve texto con caja. Sin caja no hay
  topónimo útil.
- **Dos modos de evaluación.** «Normal» (como la herramienta) y «solo topónimos», que ignora la
  cuadrícula para tener 27 mapas de prueba en vez de 8. (La segunda tabla de `evaluacion.md` es
  Tesseract, no un modo de solo topónimos; este modo se agregó en el código del experimento
  llamando a `toponimos.ubicar` directamente.) País: CO para sintéticos y OSM; lista mundial
  `cities15000` para las hojas USGS, igual que `herramientas/evaluar.py`.
- **Ubicación falsa:** error mediano > 5 km o centro estimado fuera de la huella verdadera de la
  imagen. Error: mediana y máximo de la distancia geodésica en la malla de 5×5 puntos, como en
  `evaluar.py`.
- **Equipo:** 12 hilos de CPU, 31 GB de RAM, AMD Radeon RX 9060 XT (16 GB). Tiempos en CPU con los
  12 hilos; el equipo tenía el escritorio abierto (carga de fondo baja).
- **Ajuste de umbrales:** no se ajustó ningún umbral mirando estos resultados. Sí hubo dos
  decisiones tomadas viendo un solo mapa (o01) antes de correr: el aviso de Qwen («Spotting all
  the text…», el de su entrenamiento) y sus parámetros de muestreo (con temperatura 0 entra en un
  bucle repitiendo la misma caja; se usan los recomendados por Qwen, penalización de repetición
  1,15 y semilla fija). El tope de 80 recortes y los 48 px se fijaron antes de ver resultados.

## Resultados

### Mapas sin cuadrícula (s09–s11, o01–o05), modo normal

| Configuración | Ubicados (de 8) | **Falsas** | Error mediano | Peor error máx. | Coincidencias usadas | Mapas con error mejor / peor (±10 %) | s VLM por mapa, CPU | s VLM por mapa, GPU |
|---|---|---|---|---|---|---|---|---|
| PP-OCRv5 (base) | 6 | 0 | 459 m | 7,2 km | 166 | — | 0 (OCR: 0,4–2 s) | — |
| Florence-2-base · releer | 6 | 0 | 459 m | 6,6 km | 173 | 1 / 1 | 35 | 8,7 |
| **Florence-2-base · descubrir** | 6 | 0 | **425 m** | 6,6 km | 183 | **3 / 0** | 69 | 12,5 |
| SmolVLM-256M · releer | 6 | 0 | 459 m | 7,2 km | 167 | 0 / 0 | 26 | 16,7 |
| Qwen3-VL 2B · releer ¹ | 6 | 0 | 498 m | 6,6 km | 175 | 1 / 2 | 154 (n = 3) | 8,4 |
| Qwen3-VL 2B · descubrir | 7 (+o02) | 0 | 442 m | 6,5 km | 194 | 2 / 1 | 275 | 22,2 |
| Qwen3-VL 2B · descubrir, réplica en GPU | 6 | 0 | 588 m | 6,3 km | 190 | 1 / 2 | — | 22,2 |

¹ La corrida en CPU de Qwen · releer se detuvo tras 3 mapas (s09 115 s, s10 314 s, s11 154 s);
los otros 5 se leyeron en GPU.

Por mapa (coincidencias usadas : error mediano en m):

| Mapa | Base | Florence releer | Florence descubrir | SmolVLM releer | Qwen releer | Qwen descubrir | Qwen descubrir (réplica GPU) |
|---|---|---|---|---|---|---|---|
| s09 | 13 : 16 | 13 : 16 | 14 : 14 | 13 : 16 | 13 : 16 | 16 : 13 | 15 : **731** |
| s10 | 17 : 3.731 | 18 : 3.301 | 20 : 3.186 | 17 : 3.731 | 18 : 3.301 | 22 : 3.549 | 21 : 2.972 |
| s11 | 18 : 1.392 | 20 : 1.535 | 20 : 1.142 | 18 : 1.392 | 20 : 1.535 | 21 : 859 | 22 : 1.254 |
| o01 | abstención | abstención | abstención | abstención | abstención | abstención | abstención |
| o02 | abstención | abstención | abstención | abstención | abstención | **4 : 325** | abstención |
| o03 | 47 : 316 | 51 : 317 | 53 : 323 | 48 : 315 | 52 : 301 | 53 : 333 | 55 : 444 |
| o04 | 40 : 466 | 40 : 466 | 43 : 439 | 40 : 466 | 41 : 545 | 46 : **1.171** | 45 : 422 |
| o05 | 31 : 452 | 31 : 452 | 33 : 411 | 31 : 452 | 31 : 452 | 32 : 442 | 32 : 443 |

### Los 27 mapas

- **Modo normal:** las 19 hojas con cuadrícula no cambian con ninguna configuración (los textos
  del VLM son nombres, no coordenadas). Totales: base 25 ubicados, 0 falsas; Qwen descubrir 26
  (por o02), 0 falsas; las demás 25, 0 falsas.
- **Modo «solo topónimos»** (27 mapas, Qwen con lecturas de GPU en los 19 que no se corrieron en
  CPU):

| Configuración | Ubicados | **Falsas** | Error mediano | Ganados / perdidos | Error mejor / peor |
|---|---|---|---|---|---|
| PP-OCRv5 (base) | 15 | 1 (u08) | 1.392 m | — | — |
| Florence-2-base · releer | 15 | 1 (u08) | 1.535 m | 0 / 0 | 4 / 1 |
| Florence-2-base · descubrir | 15 | 1 (u08) | 1.174 m | 0 / 0 | 6 / 2 |
| SmolVLM-256M · releer | 15 | 1 (u08) | 1.392 m | 0 / 0 | 2 / 0 |
| Qwen3-VL 2B · releer | 15 | 1 (u08) | 1.535 m | 0 / 0 | 4 / 2 |
| Qwen3-VL 2B · descubrir | 16 | 1 (u08) | 1.444 m | 1 / 0 | 5 / 3 |

La falsa de u08 (10 km) es de la base: hoja USGS de California buscada contra la lista mundial
de ciudades. Ningún VLM la corrige ni agrega otra. Las 8 hojas USGS que se abstienen en este
modo siguen abstenidas: los VLM leen nombres reales («Castle Rock», «Palo Alto», «Burlingame»)
pero también basura que coincide con algún lugar («MULA», «CASTRO», «Nacional», «Casa»,
«Centro», «Calle»), y RANSAC no encuentra cuatro coherentes y dispersos.

### Costo

| Modelo · estrategia | s por mapa, CPU (mediana, 8 mapas sin cuadrícula) | s por mapa, GPU (mismos mapas) | Aceleración | RAM pico (CPU) | VRAM del modelo (pico − reposo) |
|---|---|---|---|---|---|
| Florence-2-base · releer | 35 | 8,7 | 4,0× | 2,3 GB | 1,9 GB |
| Florence-2-base · descubrir | 69 (hojas USGS: 94–417) | 12,5 | 5,5× | 2,3 GB | 1,9 GB |
| SmolVLM-256M · releer | 26 | 16,7 | 1,5× | 2,4 GB | 0,4 GB |
| Qwen3-VL 2B · releer | 154 (n = 3) | 8,4 (n = 3; 18,6 en los 8) | 18× | ≈ 4,7 GB ² | 3,7 GB |
| Qwen3-VL 2B · descubrir | 275 | 22,2 | 12,4× | ≈ 4,7 GB ² | 4,2 GB |

Como referencia, todo el proceso actual (OCR + ajuste) tarda unos 2 s por mapa de tamaño
pantalla y unos 18 s por hoja de 6000 px. Releer las 80 cajas de una hoja USGS con Florence en
CPU suma unos 150 s.

² RSS de `llama-server` visto con `ps` durante la corrida en CPU (4,0–4,75 GB). El muestreador del
experimento sumó todos los procesos de Ollama y dio 8,7 GB, que cuenta dos veces páginas
compartidas; se reporta el valor de `ps`.

**GPU, cómo se midió.** Ollama 0.34.4 usa la GPU AMD por Vulkan sin configuración extra:
durante las llamadas `ollama ps` mostró «100% GPU» y la API (`/api/ps`) dio `size_vram` = `size`
= 2,56 GB. No hizo falta `OLLAMA_VULKAN=1` ni tocar el servicio. Florence y SmolVLM corrieron en
GPU con PyTorch 2.14.1+rocm7.2 en un entorno aparte (`~/.cache/superterritorio-vlm/venv-rocm`),
en fp32 como en CPU; dieron exactamente las mismas lecturas que en CPU. La VRAM se muestreó cada
0,25 s en `/sys/class/drm/card1/device/mem_info_vram_used`, restando la VRAM en reposo medida tras
descargar los modelos de Ollama (≈ 1,5 GB, el escritorio). En la corrida de Florence la base quedó
alta (3,2 GB, Ollama aún liberaba memoria), así que se repitió aparte con Ollama vacío: 1,93 GB.

**Ajustes usados.** Qwen: `num_ctx` 8192, `num_predict` 1024 (descubrir) y 24 (releer),
temperatura 0,7, top_p 0,8, top_k 20, `repeat_penalty` 1,15, semilla 0; mosaicos enviados en PNG
a su tamaño (≈ 500–2000 px de lado; un mosaico de 1000×700 cuesta unos 1100 tokens de entrada).
Florence: entrada fija de 768×768, 3 haces, hasta 1024 tokens. SmolVLM: 512 px sin partir la
imagen, hasta 24 tokens.

**VRAM mínima estimada.**
- *Qwen3-VL 2B:* medido 3,7–4,2 GB por encima del reposo. Eso incluye unos 0,94 GB de caché KV
  para 8192 de contexto (28 capas × 2 × 8 cabezas KV × 128 × 8192 × 2 bytes); las llamadas usan
  ≈ 2100 tokens, así que con `num_ctx` 4096 bajaría a ≈ 3,2–3,7 GB (estimado, no medido). Más lo
  que use el escritorio: **una tarjeta de 6 GB alcanza; 4 GB es justo**.
- *Florence-2-base:* medido 1,9 GB en fp32 (pesos 0,93 GB + activaciones + reserva de PyTorch).
  En fp16 debería quedar cerca de 1,2 GB (estimado). **2 GB de VRAM bastan.**
- *SmolVLM-256M:* medido 0,43 GB.

## Lectura de los resultados

1. **Ninguna ubicación falsa nueva** en ninguna configuración ni modo. El filtro del nomenclátor
   y el RANSAC aguantan la basura que leen los VLM.
2. **No se rescató ningún mapa de forma reproducible.** o01 (Bogotá) sigue abstenido con todos:
   sus nombres son barrios y vías que no están en GeoNames, y leer más no cambia eso. o02
   (Medellín) se ubicó en una corrida de Qwen (325 m) y no en la réplica.
3. **Florence-2-base · descubrir es lo único consistente:** mejora más de 10 % en 3 de 6 mapas
   ubicados sin empeorar ninguno más de 10 % (mediana 459 → 425 m, s10 3,7 → 3,2 km, s11 1,4 → 1,1 km) y en el modo de 27
   mapas mejora 6 y empeora 2. Es determinista (mismas lecturas en CPU y GPU).
4. **Qwen3-VL 2B es inestable:** sus lecturas cambian entre corridas (CPU vs. GPU) y con eso el
   resultado: s09 pasa de 13 m a 731 m en la réplica; o04 de 466 m a 1,2 km en la corrida de CPU.
   Además es el más lento (≈ 4,5 min por mapa en CPU).
5. **Releer aporta poco:** el OCR casi nunca da baja confianza; las cajas «sin coincidencia» son
   sobre todo vías y palabras comunes. SmolVLM-256M inventa texto («Route mundi puerto tejada»).
6. **El error grande de s10 no es de lectura:** con «Cali», «Jamundí» y «Tuluá» recuperados el
   error sigue en 3,0–3,5 km. Está en la geometría (anclaje de la etiqueta al símbolo en un
   pantallazo reducido), no en el OCR. Ese es el siguiente lugar donde mirar.

## Recomendación

**No integrarlo, ni por defecto ni como opción.** No vale la pena: la mejora es de decenas a unos
cientos de metros en mapas que ya se ubicaban, no rescata mapas, y cuesta 30–50 veces el tiempo
actual en CPU (69 s por mapa de pantalla, hasta 7 min por hoja escaneada) más una dependencia de
PyTorch de 1,3 GB y 0,46 GB de pesos, frente a un paquete que hoy pesa unos 13 MB de modelos. Con
GPU el costo baja a ≈ 12 s por mapa, pero la mayoría de quienes lo usen no tendrá una.

Si en el futuro se quisiera ofrecer, el candidato es **Florence-2-base con la estrategia
«descubrir», opcional y apagado por defecto** (por ejemplo `--vlm`), solo para mapas sin
cuadrícula. Antes convendría medirlo con mapas que no estén en este conjunto. Mejor inversión
inmediata: el anclaje de etiquetas (punto 6) y un nomenclátor de barrios para mapas de ciudad.

## Advertencias

- Muestra pequeña: 8 mapas sin cuadrícula; los 27 del modo «solo topónimos» incluyen hojas USGS
  contra la lista mundial, que es un caso artificial.
- Los parámetros de `superterritorio` se afinaron con este mismo conjunto (ver
  [evaluacion.md](evaluacion.md)); las cifras de la base son optimistas.
- Qwen tiene muestreo aleatorio con semilla fija; los resultados cambian entre CPU y GPU. Una sola
  réplica no alcanza para medir su varianza; lo que se ve basta para no recomendarlo.
- Ollama 0.34.4 con Qwen3-VL en CPU no respeta `think: false` en la etiqueta `qwen3-vl:2b`
  (gasta todo el presupuesto pensando); por eso se usa `qwen3-vl:2b-instruct`.
