#!/bin/bash
# Run from any directory with bash. Requires uv. Local inference never calls Groq.
set -eu
cd "$(dirname "$0")"
if ! command -v uv >/dev/null; then
  echo "Install uv first using https://docs.astral.sh/uv/getting-started/installation/"
  exit 1
fi
export UV_PROJECT_ENVIRONMENT="$PWD/.venv"
if [[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]]; then
    build="metal"
    version="0.3.19"
else
    build="cpu"
    version="0.3.38"
fi
if ! .venv/bin/python -c "import llama_cpp, streamlit, pydantic_ai, sys; assert sys.version_info[:2]==(3,12); assert llama_cpp.__version__=='$version'" >/dev/null 2>&1; then
    uv sync --python 3.12 --locked
    uv pip install --python .venv/bin/python --extra-index-url "https://abetlen.github.io/llama-cpp-python/whl/$build" --only-binary llama-cpp-python "llama-cpp-python==$version"
fi
.venv/bin/python prepare_model.py
export HOMEGUARD_DEFAULT_MODE=Local
exec .venv/bin/python -m streamlit run app.py "$@"
