#!/usr/bin/env bash
# Corre todas las lecturas del experimento en serie (para que los tiempos de CPU no se mezclen).
set -u
cd "$(dirname "$0")/../.."
PY=.venv/bin/python
SIN_CUADRICULA="s09 s10 s11 o01 o02 o03 o04 o05"
RESTO="u01 u02 u03 u04 u05 u06 u07 u08 u09 u10 s01 s02 s03 s04 s05 s12 s06 s07 s08"
L=experimentos/vlm/registros
mkdir -p "$L"
g() { local log=$1; shift; echo "== $*" >> "$L/$log.log"; $PY -m experimentos.vlm.correr generar "$@" >> "$L/$log.log" 2>&1; }
# CPU: los tiempos que se reportan
g qwen-descubrir-cpu --modelo qwen3vl-2b --estrategia descubrir --solo $SIN_CUADRICULA
g florence-releer    --modelo florence2-base --estrategia releer
g florence-descubrir --modelo florence2-base --estrategia descubrir
g smol-releer        --modelo smolvlm-256m --estrategia releer
g qwen-releer-cpu    --modelo qwen3vl-2b --estrategia releer --solo $SIN_CUADRICULA
# GPU (AMD por Vulkan en Ollama; ROCm en PyTorch para Florence y SmolVLM). Va en otra caché
# (datos/prueba/cache_vlm_gpu): tiempos y VRAM aparte; para Qwen, también la exactitud de los
# 19 mapas que no se corrieron en CPU.
TODOS="$SIN_CUADRICULA $RESTO"
g qwen-descubrir-gpu --modelo qwen3vl-2b --estrategia descubrir --gpu --solo $TODOS
g qwen-releer-gpu    --modelo qwen3vl-2b --estrategia releer --gpu --solo $TODOS
ROCM=${VLM_PY_ROCM:-$HOME/.cache/superterritorio-vlm/venv-rocm/bin/python}
if [ -x "$ROCM" ]; then
  for par in "florence2-base releer" "florence2-base descubrir" "smolvlm-256m releer"; do
    set -- $par
    echo "== $1 $2 --gpu" >> "$L/$1-$2-gpu.log"
    PYTHONPATH=. $ROCM -m experimentos.vlm.correr generar --modelo $1 --estrategia $2 --gpu \
      --solo $SIN_CUADRICULA >> "$L/$1-$2-gpu.log" 2>&1
  done
fi
echo FIN >> "$L/fin.log"
