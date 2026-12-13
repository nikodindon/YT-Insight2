import os, json, sqlite3, threading, uuid, queue, datetime, subprocess
from pathlib import Path
from flask import Flask, request, abort, jsonify
import requests
import engine as e
from local_server import local_server
from dotenv import load_dotenv
from ipaddress import IPv4Address

load_dotenv(Path(__file__).with_name(".env"), interpolate=False)
host = str(IPv4Address(os.getenv("YT_HOST", "127.0.0.1")))
allowed = {"127.0.0.1", "localhost", host}
allowed.update(name.strip().lower() for name in os.getenv("YT_ALLOWED_HOSTS", "").split(",") if name.strip())


def trusted_host(name):
    if name in allowed:
        return True
    if host != "0.0.0.0":
        return False
    try:
        IPv4Address(name)
        return True
    except ValueError:
        return False


app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=4_000_000
)
root = Path(os.getenv("YT_HOME", Path.home() / ".yt-insight2"))
root.mkdir(mode=0o700, parents=True, exist_ok=True)
tasks = queue.Queue()
port = int(os.getenv("YT_PORT", "8765"))


def db(sql, *args):
    with sqlite3.connect(root / "studio.db", timeout=10) as con:
        return [r[0] for r in con.execute(sql, args)]


db("create table if not exists jobs(id text primary key, data text)")


def save(j):
    db(
        "insert into jobs values (?,?) on conflict(id) do update set data=excluded.data",
        j["id"],
        json.dumps(j, ensure_ascii=False),
    )


def get(uid):
    rows = db("select data from jobs where id=?", uid)
    if not rows:
        abort(404)
    return json.loads(rows[0])


def work(uid):
    j = get(uid)

    def step(label):
        j.update(stage=label, state="running")
        save(j)

    try:
        step("Préparation")
        if not j["segments"]:
            for raw in db(
                "select data from jobs where json_extract(data,'$.url')=? order by rowid desc",
                j["url"],
            ):
                prev = json.loads(raw)
                if prev["segments"] and all(
                    prev[k] == j[k] for k in ("language", "whisper", "device")
                ):
                    for k in ("title", "segments", "device_used", "detected"):
                        j[k] = prev[k]
                    j["cached"] = True
                    break
            else:
                j["segments"] = e.transcribe(j, step)
        step("Transcription prête")
        if j["provider"] != "Transcription":
            j["report"] = e.analyze(j, step)
        j.update(state="done", stage="Terminé")
    except (requests.RequestException, subprocess.TimeoutExpired):
        j.update(
            state="error",
            stage="Serveur inaccessible ou délai dépassé. Vérifiez le réseau et le modèle.",
        )
    except Exception as err:
        msg = (
            "Vérifiez yt-dlp, Deno et les droits sur la vidéo."
            if j["stage"] == "Téléchargement audio"
            else (
                "Vérifiez Whisper et le périphérique."
                if not j["segments"]
                else "Vérifiez le serveur et son format de réponse."
            )
        )
        j.update(
            state="error",
            stage=(
                str(err)
                if type(err) == ValueError
                else type(err).__name__ + " · " + msg
            ),
        )
    save(j)


def worker():
    while True:
        uid = tasks.get()
        try:
            work(uid)
        except Exception:
            app.logger.exception("Erreur de stockage")
        finally:
            tasks.task_done()


@app.before_request
def guard():
    if not trusted_host(request.host.partition(":")[0].lower()):
        abort(400)
    if request.method not in ("GET", "HEAD"):
        if (
            request.headers.get("Origin") != f"http://{request.host}"
            or not request.is_json
        ):
            abort(403)


@app.after_request
def protect(r):
    r.headers.update(
        {
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        }
    )
    return r


@app.get("/")
def home():
    return app.send_static_file("index.html")


def default_models():
    return {"Local": os.getenv("LOCAL_MODEL", "").strip(),
            "LiteLLM": os.getenv("LITELLM_MODEL", "").strip()}


@app.get("/api/options")
def options():
    return jsonify(sections=e.SECTIONS, depth=list(e.DEPTH), providers=e.PROVIDERS, defaults=default_models())


@app.get("/api/jobs")
def history():
    return jsonify(
        [
            json.loads(r)
            for r in db(
                "select json_remove(data,'$.segments','$.report') from jobs order by rowid desc"
            )
        ]
    )


@app.route("/api/jobs/<uid>", methods=["GET", "DELETE"])
def detail(uid):
    j = get(uid)
    if request.method == "DELETE":
        if j["state"] in ("waiting", "running"):
            abort(409)
        db("delete from jobs where id=?", uid)
        return jsonify(ok=True)
    return jsonify(j)


@app.post("/api/models")
def discover():
    try:
        return jsonify(models=e.models(request.json["provider"]))
    except Exception:
        return (
            jsonify(
                error="Catalogue indisponible. Vérifiez la configuration ou saisissez le modèle."
            ),
            400,
        )


@app.post("/api/jobs")
def submit():
    d = request.json
    try:
        provider = d["provider"]
        model = d.get("model", "").strip() or default_models().get(provider, "")
        if provider == "LiteLLM" and not model:
            raise ValueError("Sélectionnez un modèle LiteLLM avant l’envoi.")
        depth = d["depth"]
        sections = d["sections"]
        budget = int(d.get("budget", 12000))
        device = d.get("device", "cpu")
        whisper = d.get("whisper", "small")
        lang = d.get("language", "")
        if (
            provider not in e.PROVIDERS
            or depth not in e.DEPTH
            or not isinstance(sections, list)
            or len(sections) > 8
            or not set(sections) <= set(e.SECTIONS)
            or not 2000 <= budget <= 500000
            or device not in ("cpu", "cuda")
            or whisper not in ("tiny", "base", "small", "medium", "large-v3", "turbo")
            or lang not in ("", "fr", "en", "ja", "de", "es", "it")
        ):
            raise ValueError("Options invalides.")
        raw = d.get("text", "").strip()
        url = (
            ""
            if raw
            else "https://www.youtube.com/watch?v=" + e.video_id(d["url"].strip())
        )
        title = d.get("title", "").strip()[:160] or (
            url[-11:] if url else "Document importé"
        )
        rows = e.imported(raw) if raw else []
        j = dict(
            id=uuid.uuid4().hex,
            title=title,
            url=url,
            segments=rows,
            report="",
            state="waiting",
            stage="En attente",
            date=datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            provider=provider,
            depth=depth,
            sections=sections,
            budget=budget,
            device=device,
            whisper=whisper,
            language=lang,
            model=model[:160],
            focus=d.get("focus", "").strip()[:600],
        )
    except (KeyError, AttributeError, TypeError, ValueError, OverflowError) as err:
        return (
            jsonify(
                error=(
                    str(err)
                    if type(err) == ValueError
                    else "Source ou format JSON invalide."
                )
            ),
            400,
        )
    save(j)
    tasks.put(j["id"])
    return jsonify(id=j["id"]), 202


def main():
    from waitress.server import create_server

    server = create_server(
        app, host=host, port=port, max_request_body_size=4100000
    )
    for raw in db("select data from jobs order by rowid"):
        job = json.loads(raw)
        if job["state"] == "waiting":
            tasks.put(job["id"])
        if job["state"] == "running":
            job.update(
                state="error",
                stage="Interrompu au redémarrage. Relancez pour reprendre.",
            )
            save(job)
    threading.Thread(target=worker, daemon=True).start()
    print(f"YT-Insight → écoute sur {host}:{port}", flush=True)
    if host == "0.0.0.0":
        print("Attention : accès sans authentification sur toutes les interfaces IPv4.", flush=True)
    server.run()


if __name__ == "__main__":
    with local_server():
        main()
