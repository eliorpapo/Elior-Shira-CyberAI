"""Verify the bundled weights, or fetch them once in the compact distribution."""
import hashlib
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile

NAME = "qwen2.5-0.5b-instruct-q4_k_m.gguf"
MODEL = Path(__file__).resolve().parent / "models" / NAME
HASH = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
URL = "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/" + NAME


def verify(path):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != HASH:
            raise ValueError(f"Unexpected model checksum. Inspect {path} before retrying.")


def prepare():
    MODEL.parent.mkdir(exist_ok=True)
    if not MODEL.exists():
        print("Downloading Qwen2.5-0.5B-Instruct Q4_K_M (about 469 MiB)...", flush=True)
        with NamedTemporaryFile(dir=MODEL.parent, delete=False) as target:
            path = Path(target.name)
        try:
            subprocess.run(["curl", "--fail", "--location", "--retry", "2", "--proto", "=https",
                            "--proto-redir", "=https", "--output", str(path), URL], check=True)
            verify(path)
            path.replace(MODEL)
        finally:
            path.unlink(missing_ok=True)
    else:
        verify(MODEL)
    print("Qwen weights verified. Starting local inference mode.")


if __name__ == "__main__":
    prepare()
