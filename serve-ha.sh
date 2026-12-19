#!/bin/bash
# LLM server for Home Assistant: Ternary Bonsai 2 9B (PTQ1_0) + MTP head, on the PrismML llama.cpp fork.
#   LLAMA_BIN  directory holding llama-server built from https://github.com/PrismML-Eng/llama.cpp
#   MODEL      the GGUF from https://huggingface.co/NhPro/Ternary-Bonsai-2-9B-MTP-GGUF
#   HOST=0.0.0.0 if Home Assistant runs on another machine; CTX (default 32768); PORT (default 8080)
# Thinking stays off here: the shim (shim/) turns it on per request for calculations only.
# --checkpoint-every-nt: the model is hybrid (recurrent layers), so llama-server can only reuse its cache from a
# saved checkpoint; dense checkpoints keep the 8k-token tools + device list cached when the end of the prompt
# changes (who speaks, current states): p90 latency 5.4 s -> 2.1 s on an RTX 3060.
B=${LLAMA_BIN:?set LLAMA_BIN to the llama.cpp build/bin directory}
M=${MODEL:?set MODEL to the .gguf file}
export LD_LIBRARY_PATH=$B:${CUDA_LIB:-/usr/local/cuda/lib64}:$LD_LIBRARY_PATH LLAMA_MTP_CHAIN=1
exec "$B/llama-server" -m "$M" \
  -ngl 99 -fa on -c ${CTX:-32768} -np 1 -ctk q8_0 -ctv q8_0 --host ${HOST:-127.0.0.1} --port ${PORT:-8080} \
  --spec-type draft-mtp --spec-draft-n-min 0 --spec-draft-p-min 0 --spec-draft-n-max 2 -bs \
  --checkpoint-every-nt 512 --ctx-checkpoints 64 \
  --reasoning off --alias bonsai-9b "$@"
