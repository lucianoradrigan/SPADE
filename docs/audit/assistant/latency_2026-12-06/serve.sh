#!/bin/bash
# Private Ollama instance for server-settings experiments; the system service is not touched.
# usage: serve.sh <name> [ENV=VAL ...]
name=$1; shift
env OLLAMA_HOST=127.0.0.1:11500 OLLAMA_MODELS=/usr/share/ollama/.ollama/models OLLAMA_NOPRUNE=1 "$@" /usr/local/bin/ollama serve > /mnt/datos/spade/r1206/latency/serve_$name.log 2>&1
