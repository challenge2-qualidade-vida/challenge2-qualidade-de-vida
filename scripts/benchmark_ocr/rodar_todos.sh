#!/usr/bin/env bash
# Roda os OCRs um de cada vez (cada um carrega modelos pesados) e gera o resumo.
# Uso: scripts/benchmark_ocr/rodar_todos.sh [motor ...]
set -u
cd "$(dirname "$0")"
LOGS=../../data/benchmark_ocr/logs
mkdir -p "$LOGS"
MOTORES=("$@")
if [ ${#MOTORES[@]} -eq 0 ]; then
  MOTORES=(rapidocr paddleocr easyocr doctr tesseract ollama-gemma3-12b ollama-qwen3.5-9b)
fi
for motor in "${MOTORES[@]}"; do
  echo "=== $motor ($(date +%H:%M:%S))"
  .venv/bin/python benchmark.py --motor "$motor" >"$LOGS/$motor.log" 2>&1
  echo "    saída $?; $(tail -1 "$LOGS/$motor.log")"
done
.venv/bin/python relatorio.py >../../data/benchmark_ocr/resumo.md
echo "Resumo em data/benchmark_ocr/resumo.md"
