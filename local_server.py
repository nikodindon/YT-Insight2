"""Optional llama.cpp process owned by the studio."""
import os
import shlex
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import requests


@contextmanager
def local_server():
    path = os.getenv("LOCAL_MODEL_PATH", "").strip()
    if not path:
        yield
        return
    model = Path(path).expanduser().resolve()
    if not model.is_file() or model.suffix.lower() != ".gguf":
        raise ValueError("LOCAL_MODEL_PATH doit désigner un fichier .gguf existant.")
    url = urlsplit(os.getenv("LOCAL_URL", "http://127.0.0.1:8080/v1"))
    if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
            or url.path.rstrip("/") != "/v1" or url.username or url.query or url.fragment):
        raise ValueError("Avec LOCAL_MODEL_PATH, utilisez http://127.0.0.1:PORT/v1.")
    command = [os.getenv("LLAMA_SERVER_BIN") or "llama-server",
               *shlex.split(os.getenv("LLAMA_SERVER_ARGS", "")),
               "-m", str(model), "--host", "127.0.0.1", "--port", str(url.port)]
    if os.getenv("LOCAL_MODEL"):
        command.extend(["--alias", os.environ["LOCAL_MODEL"]])
    child_env = {k: v for k, v in os.environ.items() if not k.startswith("LITELLM_")}
    if os.getenv("LOCAL_KEY"):
        child_env["LLAMA_API_KEY"] = os.environ["LOCAL_KEY"]
    with requests.Session() as session:
        session.trust_env = False
        health = f"http://127.0.0.1:{url.port}/health"
        try:
            session.get(health, timeout=1, allow_redirects=False)
        except requests.ConnectionError:
            pass
        else:
            raise RuntimeError("Port local occupé. Videz LOCAL_MODEL_PATH ou changez LOCAL_URL.")
        proc = subprocess.Popen(command, env=child_env)
        try:
            deadline = time.monotonic() + 300
            while proc.poll() is None:
                if time.monotonic() > deadline:
                    raise RuntimeError("Chargement du GGUF supérieur à cinq minutes.")
                try:
                    if session.get(health, timeout=2, allow_redirects=False).status_code == 200:
                        break
                except requests.RequestException:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("Échec du lancement de llama-server. Vérifiez ses journaux.")
            yield
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
