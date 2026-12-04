# Resultados del experimento VLM

Ubicación falsa: error mediano > 5000 m o centro estimado fuera de la hoja.

## Modo normal, mapas sin cuadrícula (s09–s11, o01–o05)

| configuración | mapas | ubicados | **falsas** | error mediano (m) | peor error máx. (m) | coincidencias usadas | ganados / perdidos | error mejor / peor | s VLM en CPU por mapa (mediana) |
|---|---|---|---|---|---|---|---|---|---|
| pp-ocrv5 | 8 | 6 | 0 | 459 | 7.197 | 166 | 0 / 0 | 0 / 0 | 0.0 |
| florence2-base-descubrir | 8 | 6 | 0 | 425 | 6.568 | 183 | 0 / 0 | 3 / 0 | 68.7 |
| florence2-base-releer | 8 | 6 | 0 | 459 | 6.621 | 173 | 0 / 0 | 1 / 1 | 34.8 |
| qwen3vl-2b-descubrir | 8 | 7 | 0 | 442 | 6.506 | 194 | 1 / 0 | 2 / 1 | 275.1 |
| qwen3vl-2b-releer | 8 | 6 | 0 | 498 | 6.621 | 175 | 0 / 0 | 1 / 2 | 153.5 (n=3) |
| smolvlm-256m-releer | 8 | 6 | 0 | 459 | 7.197 | 167 | 0 / 0 | 0 / 0 | 25.5 |
| florence2-base-descubrir@gpu | 8 | 6 | 0 | 425 | 6.568 | 183 | 0 / 0 | 3 / 0 | — |
| florence2-base-releer@gpu | 8 | 6 | 0 | 459 | 6.621 | 173 | 0 / 0 | 1 / 1 | — |
| qwen3vl-2b-descubrir@gpu | 8 | 6 | 0 | 588 | 6.287 | 190 | 0 / 0 | 1 / 2 | — |
| qwen3vl-2b-releer@gpu (3 de 8) | 3 | 3 | 0 | 1.535 | 6.621 | 51 | 0 / 0 | 1 / 1 | — |
| smolvlm-256m-releer@gpu | 8 | 6 | 0 | 459 | 7.197 | 167 | 0 / 0 | 0 / 0 | — |

## Modo normal, los 27 mapas

| configuración | mapas | ubicados | **falsas** | error mediano (m) | peor error máx. (m) | coincidencias usadas | ganados / perdidos | error mejor / peor | s VLM en CPU por mapa (mediana) |
|---|---|---|---|---|---|---|---|---|---|
| pp-ocrv5 | 27 | 25 | 0 | 157 | 7.197 | 501 | 0 / 0 | 0 / 0 | 0.0 |
| florence2-base-descubrir | 27 | 25 | 0 | 157 | 6.568 | 518 | 0 / 0 | 3 / 0 | 94.0 |
| florence2-base-releer | 27 | 25 | 0 | 157 | 6.621 | 508 | 0 / 0 | 1 / 1 | 36.7 |
| qwen3vl-2b-descubrir | 27 | 26 | 0 | 188 | 6.506 | 529 | 1 / 0 | 2 / 1 | 275.1 (n=8) |
| qwen3vl-2b-releer | 27 | 25 | 0 | 157 | 6.621 | 510 | 0 / 0 | 1 / 2 | 153.5 (n=3) |
| smolvlm-256m-releer | 27 | 25 | 0 | 157 | 7.197 | 502 | 0 / 0 | 0 / 0 | 29.0 |
| florence2-base-descubrir@gpu (8 de 27) | 8 | 6 | 0 | 425 | 6.568 | 183 | 0 / 0 | 3 / 0 | — |
| florence2-base-releer@gpu (8 de 27) | 8 | 6 | 0 | 459 | 6.621 | 173 | 0 / 0 | 1 / 1 | — |
| qwen3vl-2b-descubrir@gpu (8 de 27) | 8 | 6 | 0 | 588 | 6.287 | 190 | 0 / 0 | 1 / 2 | — |
| qwen3vl-2b-releer@gpu (3 de 27) | 3 | 3 | 0 | 1.535 | 6.621 | 51 | 0 / 0 | 1 / 1 | — |
| smolvlm-256m-releer@gpu (8 de 27) | 8 | 6 | 0 | 459 | 7.197 | 167 | 0 / 0 | 0 / 0 | — |

## Modo «solo topónimos» (se ignora la cuadrícula), los 27 mapas

| configuración | mapas | ubicados | **falsas** | error mediano (m) | peor error máx. (m) | coincidencias usadas | ganados / perdidos | error mejor / peor | s VLM en CPU por mapa (mediana) |
|---|---|---|---|---|---|---|---|---|---|
| pp-ocrv5 | 27 | 15 | 1 | 1.392 | 19.776 | 289 | 0 / 0 | 0 / 0 | 0.0 |
| florence2-base-descubrir | 27 | 15 | 1 | 1.174 | 19.776 | 326 | 0 / 0 | 6 / 2 | 94.0 |
| florence2-base-releer | 27 | 15 | 1 | 1.535 | 19.776 | 304 | 0 / 0 | 4 / 1 | 36.7 |
| qwen3vl-2b-descubrir | 27 | 16 | 1 | 1.444 | 19.776 | 347 | 1 / 0 | 5 / 3 | 275.1 (n=8) |
| qwen3vl-2b-releer | 27 | 15 | 1 | 1.535 | 19.776 | 307 | 0 / 0 | 4 / 2 | 153.5 (n=3) |
| smolvlm-256m-releer | 27 | 15 | 1 | 1.392 | 19.776 | 292 | 0 / 0 | 2 / 0 | 29.0 |
| florence2-base-descubrir@gpu (8 de 27) | 8 | 6 | 0 | 425 | 6.568 | 183 | 0 / 0 | 3 / 0 | — |
| florence2-base-releer@gpu (8 de 27) | 8 | 6 | 0 | 459 | 6.621 | 173 | 0 / 0 | 1 / 1 | — |
| qwen3vl-2b-descubrir@gpu (8 de 27) | 8 | 6 | 0 | 588 | 6.287 | 190 | 0 / 0 | 1 / 2 | — |
| qwen3vl-2b-releer@gpu (3 de 27) | 3 | 3 | 0 | 1.535 | 6.621 | 51 | 0 / 0 | 1 / 1 | — |
| smolvlm-256m-releer@gpu (8 de 27) | 8 | 6 | 0 | 459 | 7.197 | 167 | 0 / 0 | 0 / 0 | — |

## Detalle por mapa (modo solo topónimos)

| id | configuración | estado | usados | nuevos | error mediano (m) | error máx. (m) | falsa | s VLM |
|---|---|---|---|---|---|---|---|---|
| u01 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| u01 | florence2-base-descubrir | abstencion | 0 | 10 | — | — | — | 260.8 |
| u01 | florence2-base-releer | abstencion | 0 | 1 | — | — | — | 151.4 |
| u01 | qwen3vl-2b-descubrir | abstencion | 0 | 6 | — | — | — | 102.0 (GPU) |
| u01 | qwen3vl-2b-releer | abstencion | 0 | 2 | — | — | — | 80.9 (GPU) |
| u01 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 117.5 |
| u02 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| u02 | florence2-base-descubrir | abstencion | 0 | 3 | — | — | — | 162.6 |
| u02 | florence2-base-releer | abstencion | 0 | 1 | — | — | — | 147.9 |
| u02 | qwen3vl-2b-descubrir | abstencion | 0 | 5 | — | — | — | 100.3 (GPU) |
| u02 | qwen3vl-2b-releer | abstencion | 0 | 2 | — | — | — | 79.7 (GPU) |
| u02 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 108.3 |
| u03 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| u03 | florence2-base-descubrir | abstencion | 0 | 2 | — | — | — | 264.0 |
| u03 | florence2-base-releer | abstencion | 0 | 0 | — | — | — | 152.1 |
| u03 | qwen3vl-2b-descubrir | abstencion | 0 | 5 | — | — | — | 114.2 (GPU) |
| u03 | qwen3vl-2b-releer | abstencion | 0 | 2 | — | — | — | 82.3 (GPU) |
| u03 | smolvlm-256m-releer | abstencion | 0 | 1 | — | — | — | 112.4 |
| u04 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| u04 | florence2-base-descubrir | abstencion | 0 | 1 | — | — | — | 175.1 |
| u04 | florence2-base-releer | abstencion | 0 | 0 | — | — | — | 153.9 |
| u04 | qwen3vl-2b-descubrir | abstencion | 0 | 0 | — | — | — | 105.4 (GPU) |
| u04 | qwen3vl-2b-releer | abstencion | 0 | 0 | — | — | — | 79.7 (GPU) |
| u04 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 105.8 |
| u05 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| u05 | florence2-base-descubrir | abstencion | 0 | 2 | — | — | — | 94.0 |
| u05 | florence2-base-releer | abstencion | 0 | 1 | — | — | — | 110.9 |
| u05 | qwen3vl-2b-descubrir | abstencion | 0 | 5 | — | — | — | 100.2 (GPU) |
| u05 | qwen3vl-2b-releer | abstencion | 0 | 1 | — | — | — | 58.7 (GPU) |
| u05 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 81.2 |
| u06 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| u06 | florence2-base-descubrir | abstencion | 0 | 5 | — | — | — | 377.5 |
| u06 | florence2-base-releer | abstencion | 0 | 0 | — | — | — | 136.5 |
| u06 | qwen3vl-2b-descubrir | abstencion | 0 | 5 | — | — | — | 82.6 (GPU) |
| u06 | qwen3vl-2b-releer | abstencion | 0 | 2 | — | — | — | 82.1 (GPU) |
| u06 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 116.4 |
| u07 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| u07 | florence2-base-descubrir | abstencion | 0 | 3 | — | — | — | 406.2 |
| u07 | florence2-base-releer | abstencion | 0 | 0 | — | — | — | 144.4 |
| u07 | qwen3vl-2b-descubrir | abstencion | 0 | 2 | — | — | — | 102.2 (GPU) |
| u07 | qwen3vl-2b-releer | abstencion | 0 | 0 | — | — | — | 82.2 (GPU) |
| u07 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 117.2 |
| u08 | pp-ocrv5 | ubicado | 5 | 0 | 10.070 | 19.776 | **sí** | 0.0 |
| u08 | florence2-base-descubrir | ubicado | 5 | 0 | 10.070 | 19.776 | **sí** | 417.3 |
| u08 | florence2-base-releer | ubicado | 5 | 0 | 10.070 | 19.776 | **sí** | 152.0 |
| u08 | qwen3vl-2b-descubrir | ubicado | 5 | 6 | 10.070 | 19.776 | **sí** | 100.6 (GPU) |
| u08 | qwen3vl-2b-releer | ubicado | 5 | 2 | 10.070 | 19.776 | **sí** | 79.0 (GPU) |
| u08 | smolvlm-256m-releer | ubicado | 5 | 0 | 10.070 | 19.776 | **sí** | 119.8 |
| u09 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| u09 | florence2-base-descubrir | abstencion | 0 | 3 | — | — | — | 347.2 |
| u09 | florence2-base-releer | abstencion | 0 | 1 | — | — | — | 140.6 |
| u09 | qwen3vl-2b-descubrir | abstencion | 0 | 4 | — | — | — | 89.4 (GPU) |
| u09 | qwen3vl-2b-releer | abstencion | 0 | 1 | — | — | — | 79.1 (GPU) |
| u09 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 119.9 |
| u10 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| u10 | florence2-base-descubrir | abstencion | 0 | 4 | — | — | — | 351.7 |
| u10 | florence2-base-releer | abstencion | 0 | 3 | — | — | — | 145.9 |
| u10 | qwen3vl-2b-descubrir | abstencion | 0 | 13 | — | — | — | 81.7 (GPU) |
| u10 | qwen3vl-2b-releer | abstencion | 0 | 8 | — | — | — | 80.1 (GPU) |
| u10 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 111.7 |
| s01 | pp-ocrv5 | ubicado | 17 | 0 | 908 | 1.410 | no | 0.0 |
| s01 | florence2-base-descubrir | ubicado | 18 | 5 | 1.078 | 1.836 | no | 79.7 |
| s01 | florence2-base-releer | ubicado | 18 | 1 | 808 | 1.372 | no | 21.1 |
| s01 | qwen3vl-2b-descubrir | ubicado | 19 | 6 | 1.374 | 2.356 | no | 23.1 (GPU) |
| s01 | qwen3vl-2b-releer | ubicado | 18 | 1 | 808 | 1.372 | no | 11.0 (GPU) |
| s01 | smolvlm-256m-releer | ubicado | 18 | 1 | 808 | 1.372 | no | 14.4 |
| s02 | pp-ocrv5 | ubicado | 18 | 0 | 2.111 | 3.500 | no | 0.0 |
| s02 | florence2-base-descubrir | ubicado | 21 | 6 | 1.259 | 2.048 | no | 51.5 |
| s02 | florence2-base-releer | ubicado | 19 | 1 | 1.601 | 2.586 | no | 18.1 |
| s02 | qwen3vl-2b-descubrir | ubicado | 21 | 3 | 1.885 | 3.163 | no | 21.5 (GPU) |
| s02 | qwen3vl-2b-releer | ubicado | 19 | 2 | 1.601 | 2.586 | no | 8.9 (GPU) |
| s02 | smolvlm-256m-releer | ubicado | 19 | 1 | 1.601 | 2.586 | no | 12.5 |
| s03 | pp-ocrv5 | ubicado | 12 | 0 | 952 | 1.586 | no | 0.0 |
| s03 | florence2-base-descubrir | ubicado | 16 | 6 | 1.174 | 1.924 | no | 39.1 |
| s03 | florence2-base-releer | ubicado | 12 | 0 | 952 | 1.586 | no | 16.0 |
| s03 | qwen3vl-2b-descubrir | ubicado | 17 | 7 | 856 | 1.417 | no | 19.8 (GPU) |
| s03 | qwen3vl-2b-releer | ubicado | 13 | 1 | 1.018 | 1.637 | no | 9.4 (GPU) |
| s03 | smolvlm-256m-releer | ubicado | 12 | 0 | 952 | 1.586 | no | 12.0 |
| s04 | pp-ocrv5 | ubicado | 15 | 0 | 1.472 | 2.715 | no | 0.0 |
| s04 | florence2-base-descubrir | ubicado | 18 | 3 | 1.309 | 2.401 | no | 54.0 |
| s04 | florence2-base-releer | ubicado | 16 | 1 | 1.555 | 2.823 | no | 25.6 |
| s04 | qwen3vl-2b-descubrir | ubicado | 19 | 5 | 1.514 | 2.638 | no | 19.5 (GPU) |
| s04 | qwen3vl-2b-releer | ubicado | 16 | 1 | 1.555 | 2.823 | no | 13.6 (GPU) |
| s04 | smolvlm-256m-releer | ubicado | 15 | 0 | 1.472 | 2.715 | no | 17.7 |
| s05 | pp-ocrv5 | ubicado | 16 | 0 | 2.874 | 6.228 | no | 0.0 |
| s05 | florence2-base-descubrir | ubicado | 19 | 5 | 2.972 | 3.309 | no | 109.8 |
| s05 | florence2-base-releer | ubicado | 19 | 3 | 2.169 | 3.737 | no | 26.6 |
| s05 | qwen3vl-2b-descubrir | ubicado | 21 | 9 | 2.576 | 4.927 | no | 19.4 (GPU) |
| s05 | qwen3vl-2b-releer | ubicado | 18 | 2 | 2.676 | 5.588 | no | 13.6 (GPU) |
| s05 | smolvlm-256m-releer | ubicado | 16 | 0 | 2.874 | 6.228 | no | 17.8 |
| s12 | pp-ocrv5 | ubicado | 18 | 0 | 2.315 | 3.373 | no | 0.0 |
| s12 | florence2-base-descubrir | ubicado | 20 | 4 | 2.360 | 2.726 | no | 118.7 |
| s12 | florence2-base-releer | ubicado | 19 | 1 | 2.169 | 3.524 | no | 22.4 |
| s12 | qwen3vl-2b-descubrir | ubicado | 23 | 8 | 2.391 | 3.631 | no | 23.1 (GPU) |
| s12 | qwen3vl-2b-releer | ubicado | 20 | 2 | 2.061 | 3.320 | no | 12.0 (GPU) |
| s12 | smolvlm-256m-releer | ubicado | 18 | 0 | 2.315 | 3.373 | no | 16.7 |
| s06 | pp-ocrv5 | ubicado | 11 | 0 | 2.288 | 4.263 | no | 0.0 |
| s06 | florence2-base-descubrir | ubicado | 13 | 3 | 2.250 | 4.379 | no | 88.3 |
| s06 | florence2-base-releer | ubicado | 11 | 0 | 2.288 | 4.263 | no | 19.8 |
| s06 | qwen3vl-2b-descubrir | ubicado | 13 | 3 | 2.340 | 4.375 | no | 15.7 (GPU) |
| s06 | qwen3vl-2b-releer | ubicado | 11 | 0 | 2.288 | 4.263 | no | 9.4 (GPU) |
| s06 | smolvlm-256m-releer | ubicado | 11 | 0 | 2.288 | 4.263 | no | 14.9 |
| s07 | pp-ocrv5 | ubicado | 11 | 0 | 1.046 | 1.777 | no | 0.0 |
| s07 | florence2-base-descubrir | ubicado | 13 | 3 | 940 | 1.619 | no | 88.5 |
| s07 | florence2-base-releer | ubicado | 12 | 1 | 1.032 | 1.753 | no | 34.7 |
| s07 | qwen3vl-2b-descubrir | ubicado | 15 | 5 | 2.182 | 3.424 | no | 21.0 (GPU) |
| s07 | qwen3vl-2b-releer | ubicado | 12 | 1 | 1.032 | 1.753 | no | 18.3 (GPU) |
| s07 | smolvlm-256m-releer | ubicado | 11 | 0 | 1.046 | 1.777 | no | 24.8 |
| s08 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| s08 | florence2-base-descubrir | abstencion | 0 | 0 | — | — | — | 67.7 |
| s08 | florence2-base-releer | abstencion | 0 | 0 | — | — | — | 21.2 |
| s08 | qwen3vl-2b-descubrir | abstencion | 0 | 1 | — | — | — | 15.8 (GPU) |
| s08 | qwen3vl-2b-releer | abstencion | 0 | 0 | — | — | — | 8.9 (GPU) |
| s08 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 15.2 |
| s09 | pp-ocrv5 | ubicado | 13 | 0 | 16 | 43 | no | 0.0 |
| s09 | florence2-base-descubrir | ubicado | 14 | 1 | 14 | 47 | no | 45.2 |
| s09 | florence2-base-releer | ubicado | 13 | 0 | 16 | 43 | no | 12.2 |
| s09 | qwen3vl-2b-descubrir | ubicado | 16 | 4 | 13 | 46 | no | 327.9 |
| s09 | qwen3vl-2b-releer | ubicado | 13 | 1 | 16 | 43 | no | 114.6 |
| s09 | smolvlm-256m-releer | ubicado | 13 | 0 | 16 | 43 | no | 9.1 |
| s09 | florence2-base-descubrir@gpu | ubicado | 14 | 1 | 14 | 47 | no | 12.0 (GPU) |
| s09 | florence2-base-releer@gpu | ubicado | 13 | 0 | 16 | 43 | no | 4.9 (GPU) |
| s09 | qwen3vl-2b-descubrir@gpu | ubicado | 15 | 2 | 731 | 1.173 | no | 12.1 (GPU) |
| s09 | qwen3vl-2b-releer@gpu | ubicado | 13 | 1 | 16 | 43 | no | 7.3 (GPU) |
| s09 | smolvlm-256m-releer@gpu | ubicado | 13 | 0 | 16 | 43 | no | 6.3 (GPU) |
| s10 | pp-ocrv5 | ubicado | 17 | 0 | 3.731 | 7.197 | no | 0.0 |
| s10 | florence2-base-descubrir | ubicado | 20 | 4 | 3.186 | 6.568 | no | 95.9 |
| s10 | florence2-base-releer | ubicado | 18 | 1 | 3.301 | 6.621 | no | 32.9 |
| s10 | qwen3vl-2b-descubrir | ubicado | 22 | 10 | 3.549 | 6.506 | no | 441.7 |
| s10 | qwen3vl-2b-releer | ubicado | 18 | 1 | 3.301 | 6.621 | no | 314.4 |
| s10 | smolvlm-256m-releer | ubicado | 17 | 0 | 3.731 | 7.197 | no | 21.9 |
| s10 | florence2-base-descubrir@gpu | ubicado | 20 | 4 | 3.186 | 6.568 | no | 21.9 (GPU) |
| s10 | florence2-base-releer@gpu | ubicado | 18 | 1 | 3.301 | 6.621 | no | 8.5 (GPU) |
| s10 | qwen3vl-2b-descubrir@gpu | ubicado | 21 | 9 | 2.972 | 6.287 | no | 16.8 (GPU) |
| s10 | qwen3vl-2b-releer@gpu | ubicado | 18 | 1 | 3.301 | 6.621 | no | 18.9 (GPU) |
| s10 | smolvlm-256m-releer@gpu | ubicado | 17 | 0 | 3.731 | 7.197 | no | 9.8 (GPU) |
| s11 | pp-ocrv5 | ubicado | 18 | 0 | 1.392 | 2.490 | no | 0.0 |
| s11 | florence2-base-descubrir | ubicado | 20 | 2 | 1.142 | 2.053 | no | 83.9 |
| s11 | florence2-base-releer | ubicado | 20 | 2 | 1.535 | 2.590 | no | 15.7 |
| s11 | qwen3vl-2b-descubrir | ubicado | 21 | 6 | 859 | 1.464 | no | 269.3 |
| s11 | qwen3vl-2b-releer | ubicado | 20 | 2 | 1.535 | 2.590 | no | 153.5 |
| s11 | smolvlm-256m-releer | ubicado | 18 | 0 | 1.392 | 2.490 | no | 11.2 |
| s11 | florence2-base-descubrir@gpu | ubicado | 20 | 2 | 1.142 | 2.053 | no | 17.1 (GPU) |
| s11 | florence2-base-releer@gpu | ubicado | 20 | 2 | 1.535 | 2.590 | no | 4.2 (GPU) |
| s11 | qwen3vl-2b-descubrir@gpu | ubicado | 22 | 5 | 1.254 | 2.443 | no | 16.7 (GPU) |
| s11 | qwen3vl-2b-releer@gpu | ubicado | 20 | 2 | 1.535 | 2.590 | no | 8.4 (GPU) |
| s11 | smolvlm-256m-releer@gpu | ubicado | 18 | 0 | 1.392 | 2.490 | no | 5.2 (GPU) |
| o01 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| o01 | florence2-base-descubrir | abstencion | 0 | 3 | — | — | — | 143.4 |
| o01 | florence2-base-releer | abstencion | 0 | 1 | — | — | — | 40.7 |
| o01 | qwen3vl-2b-descubrir | abstencion | 0 | 8 | — | — | — | 439.8 |
| o01 | qwen3vl-2b-releer | abstencion | 0 | 0 | — | — | — | 23.0 (GPU) |
| o01 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 36.1 |
| o01 | florence2-base-descubrir@gpu | abstencion | 0 | 3 | — | — | — | 23.5 (GPU) |
| o01 | florence2-base-releer@gpu | abstencion | 0 | 1 | — | — | — | 10.5 (GPU) |
| o01 | qwen3vl-2b-descubrir@gpu | abstencion | 0 | 6 | — | — | — | 27.2 (GPU) |
| o01 | smolvlm-256m-releer@gpu | abstencion | 0 | 0 | — | — | — | 36.1 (GPU) |
| o02 | pp-ocrv5 | abstencion | 0 | 0 | — | — | — | 0.0 |
| o02 | florence2-base-descubrir | abstencion | 0 | 7 | — | — | — | 68.7 |
| o02 | florence2-base-releer | abstencion | 0 | 0 | — | — | — | 36.7 |
| o02 | qwen3vl-2b-descubrir | ubicado | 4 | 5 | 325 | 618 | no | 272.6 |
| o02 | qwen3vl-2b-releer | abstencion | 0 | 2 | — | — | — | 18.3 (GPU) |
| o02 | smolvlm-256m-releer | abstencion | 0 | 0 | — | — | — | 29.0 |
| o02 | florence2-base-descubrir@gpu | abstencion | 0 | 7 | — | — | — | 12.5 (GPU) |
| o02 | florence2-base-releer@gpu | abstencion | 0 | 0 | — | — | — | 8.9 (GPU) |
| o02 | qwen3vl-2b-descubrir@gpu | abstencion | 0 | 2 | — | — | — | 22.5 (GPU) |
| o02 | smolvlm-256m-releer@gpu | abstencion | 0 | 0 | — | — | — | 35.2 (GPU) |
| o03 | pp-ocrv5 | ubicado | 47 | 0 | 316 | 606 | no | 0.0 |
| o03 | florence2-base-descubrir | ubicado | 53 | 7 | 323 | 595 | no | 68.6 |
| o03 | florence2-base-releer | ubicado | 51 | 6 | 317 | 593 | no | 57.3 |
| o03 | qwen3vl-2b-descubrir | ubicado | 53 | 7 | 333 | 647 | no | 277.6 |
| o03 | qwen3vl-2b-releer | ubicado | 52 | 6 | 301 | 574 | no | 31.9 (GPU) |
| o03 | smolvlm-256m-releer | ubicado | 48 | 1 | 315 | 606 | no | 45.4 |
| o03 | florence2-base-descubrir@gpu | ubicado | 53 | 7 | 323 | 595 | no | 12.6 (GPU) |
| o03 | florence2-base-releer@gpu | ubicado | 51 | 6 | 317 | 593 | no | 15.0 (GPU) |
| o03 | qwen3vl-2b-descubrir@gpu | ubicado | 55 | 10 | 444 | 664 | no | 23.1 (GPU) |
| o03 | smolvlm-256m-releer@gpu | ubicado | 48 | 1 | 315 | 606 | no | 26.7 (GPU) |
| o04 | pp-ocrv5 | ubicado | 40 | 0 | 466 | 979 | no | 0.0 |
| o04 | florence2-base-descubrir | ubicado | 43 | 4 | 439 | 841 | no | 60.3 |
| o04 | florence2-base-releer | ubicado | 40 | 0 | 466 | 979 | no | 49.5 |
| o04 | qwen3vl-2b-descubrir | ubicado | 46 | 7 | 1.171 | 2.076 | no | 223.4 |
| o04 | qwen3vl-2b-releer | ubicado | 41 | 1 | 545 | 1.076 | no | 29.3 (GPU) |
| o04 | smolvlm-256m-releer | ubicado | 40 | 0 | 466 | 979 | no | 41.6 |
| o04 | florence2-base-descubrir@gpu | ubicado | 43 | 4 | 439 | 841 | no | 11.2 (GPU) |
| o04 | florence2-base-releer@gpu | ubicado | 40 | 0 | 466 | 979 | no | 13.1 (GPU) |
| o04 | qwen3vl-2b-descubrir@gpu | ubicado | 45 | 9 | 422 | 887 | no | 21.9 (GPU) |
| o04 | smolvlm-256m-releer@gpu | ubicado | 40 | 0 | 466 | 979 | no | 22.2 (GPU) |
| o05 | pp-ocrv5 | ubicado | 31 | 0 | 452 | 758 | no | 0.0 |
| o05 | florence2-base-descubrir | ubicado | 33 | 5 | 411 | 727 | no | 45.1 |
| o05 | florence2-base-releer | ubicado | 31 | 0 | 452 | 758 | no | 29.2 |
| o05 | qwen3vl-2b-descubrir | ubicado | 32 | 4 | 442 | 745 | no | 228.7 |
| o05 | qwen3vl-2b-releer | ubicado | 31 | 0 | 452 | 758 | no | 15.7 (GPU) |
| o05 | smolvlm-256m-releer | ubicado | 31 | 0 | 452 | 758 | no | 21.1 |
| o05 | florence2-base-descubrir@gpu | ubicado | 33 | 5 | 411 | 727 | no | 8.9 (GPU) |
| o05 | florence2-base-releer@gpu | ubicado | 31 | 0 | 452 | 758 | no | 7.5 (GPU) |
| o05 | qwen3vl-2b-descubrir@gpu | ubicado | 32 | 6 | 443 | 746 | no | 25.1 (GPU) |
| o05 | smolvlm-256m-releer@gpu | ubicado | 31 | 0 | 452 | 758 | no | 11.1 (GPU) |

## Tiempo del VLM por mapa: CPU frente a GPU (mismos mapas)

| configuración | mapas con ambos | s CPU (mediana) | s GPU (mediana) | aceleración |
|---|---|---|---|---|
| florence2-base-descubrir | 8 | 68.7 | 12.5 | 5.5× |
| florence2-base-releer | 8 | 34.8 | 8.7 | 4.0× |
| qwen3vl-2b-descubrir | 8 | 275.1 | 22.2 | 12.4× |
| qwen3vl-2b-releer | 3 | 153.5 | 8.4 | 18.3× |
| smolvlm-256m-releer | 8 | 25.5 | 16.7 | 1.5× |

## Memoria y carga

| modelo · estrategia | dispositivo | carga (s) | RAM pico (MB) | VRAM en reposo (MB) | VRAM pico (MB) | VRAM del modelo (MB) |
|---|---|---|---|---|---|---|
| florence2-base · descubrir | CPU | 4.8 | 2291 | — | — | — |
| florence2-base · releer | CPU | 6.5 | 2287 | — | — | — |
| qwen3vl-2b · descubrir | CPU | 0.6 | 8710 | — | — | — |
| smolvlm-256m · releer | CPU | 6.2 | 2358 | — | — | — |
| florence2-base · descubrir | GPU | 4.5 | 2573 | 3196 | 5113 | 1917 |
| florence2-base · releer | GPU | 4.3 | 2989 | 3296 | 5211 | 1915 |
| qwen3vl-2b · descubrir | GPU | 2.2 | 9636 | 1509 | 5745 | 4236 |
| qwen3vl-2b · releer | GPU | 4.2 | 9005 | 1584 | 5254 | 3670 |
| smolvlm-256m · releer | GPU | 4.1 | 3054 | 1505 | 1936 | 431 |
