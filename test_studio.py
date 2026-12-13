import os, tempfile, unittest, json, threading, subprocess
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import engine as e
import local_server

tmp = tempfile.TemporaryDirectory()
os.environ["YT_HOME"] = tmp.name
import app as a


class Server(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"data":[{"id":"demo"}]}')

    def do_POST(self):
        self.server.payload = json.loads(
            self.rfile.read(int(self.headers["Content-Length"]))
        )
        self.server.auth = self.headers.get("Authorization")
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"choices":[{"message":{"content":"# Synthese"}}]}')


class Studio(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, LOCAL_MODEL="", LITELLM_MODEL="", LITELLM_MASTER_KEY=""))
        self.assertEqual(a.root, Path(tmp.name))
        a.db("delete from jobs")
        self.c = a.app.test_client()
        self.data = dict(
            provider="Transcription",
            depth="Standard",
            sections=["Forces"],
            text="Bonjour",
        )

    def submit(self, **changes):
        return self.c.post(
            "/api/jobs",
            json=self.data | changes,
            headers={"Origin": "http://localhost"},
        )

    def run_job(self, **changes):
        r = self.submit(**changes)
        self.assertEqual(r.status_code, 202, r.data)
        uid = r.json["id"]
        a.work(uid)
        return self.c.get("/api/jobs/" + uid).json

    def test_origin(self):
        self.assertEqual(self.c.post("/api/jobs", json=self.data).status_code, 403)

    def test_lan(self):
        with patch.object(a, "host", "0.0.0.0"):
            url = "http://192.168.1.15:8765"
            with self.c.get("/", base_url=url) as response:
                self.assertEqual(response.status_code, 200)
            for origin, expected in [(url, 202), ("http://other.invalid", 403)]:
                response = self.c.post("/api/jobs", base_url=url, json=self.data,
                                       headers={"Origin": origin})
                self.assertEqual(response.status_code, expected)
            self.assertEqual(self.c.get("/", base_url="http://bad.invalid").status_code, 400)

    def test_host(self):
        self.assertEqual(
            self.c.get("/", headers={"Host": "test.invalid"}).status_code, 400
        )

    def test_url(self):
        for url in [
            "https://youtu.be/12345678901?t=2",
            "https://youtube.com/shorts/12345678901",
            "https://www.youtube.com/watch?v=12345678901&list=xyz",
        ]:
            self.assertEqual(e.video_id(url), "12345678901")

    def test_invalid(self):
        for case in [
            dict(text="", url="https://youtube.com.invalid/watch?v=12345678901"),
            dict(text="{}"),
            dict(text='{"segments":[{"start":-3,"text":"a"}]}'),
            dict(budget=0),
            dict(provider="LiteLLM"),
            dict(sections=["unknown"]),
        ]:
            self.assertEqual(self.submit(**case).status_code, 400)

    def test_archive(self):
        j = self.run_job(
            text='{"transcription":{"segments":[{"start":67.5,"text":"é"}]}}'
        )
        self.assertEqual(e.stamp(j["segments"][0]["start"]), "[01:07] ")
        self.assertEqual(e.imported(json.dumps(j)), j["segments"])

    def test_variants(self):
        self.assertNotEqual(self.run_job()["id"], self.run_job()["id"])
        self.assertNotIn("segments", self.c.get("/api/jobs").json[0])

    def test_cache(self):
        def transcribe(j, cb):
            j.update(device_used="cpu", detected="fr")
            return e.imported("bonjour")

        opts = dict(url="https://youtu.be/12345678901", text="")
        with patch.object(e, "transcribe", side_effect=transcribe) as m:
            self.run_job(**opts)
            self.assertTrue(self.run_job(**opts)["cached"])
            for k, v in [("language", "en"), ("device", "cuda"), ("whisper", "tiny")]:
                self.run_job(**opts, **{k: v})
            self.assertEqual(m.call_count, 4)

    def test_failed_analysis_keeps_text(self):
        with patch.object(e, "analyze", side_effect=ValueError("Erreur")):
            j = self.run_job(provider="Local")
            self.assertEqual(j["state"], "error")
            self.assertEqual(j["segments"][0]["text"], "Bonjour")

    def test_http(self):
        with HTTPServer(("127.0.0.1", 0), Server) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{server.server_port}/v1"
            with patch.dict(
                os.environ,
                LOCAL_URL=url,
                LITELLM_URL=url,
                LITELLM_KEY="fake",
                LOCAL_KEY="",
            ):
                self.assertEqual(self.run_job(provider="Local")["model"], "demo")
                self.assertIsNone(server.auth)
                j = self.run_job(provider="LiteLLM", model="test")
                self.assertEqual(server.auth, "Bearer fake")
                self.assertEqual(server.payload["model"], "test")
                self.assertEqual(j["report"], "# Synthese")
                self.assertNotIn("fake", json.dumps(j))
                with patch.dict(os.environ, LITELLM_KEY="", LITELLM_MASTER_KEY="private-test", LITELLM_MODEL="alias", LOCAL_MODEL="gguf"):
                    self.assertEqual(self.run_job(provider="LiteLLM")["model"], "alias")
                    self.assertEqual(server.auth, "Bearer private-test")
                    self.assertEqual(self.run_job(provider="Local")["model"], "gguf")
                    self.assertIsNone(server.auth)
                    self.assertNotIn("private-test", self.c.get("/api/options").get_data(as_text=True))
            server.shutdown()

    def test_codex(self):
        def fake(cmd, **kw):
            self.assertNotIn("LITELLM_KEY", kw["env"])
            if cmd[1] == "exec":
                self.assertIn("read-only", cmd)
                self.assertIn("shell_tool", cmd)
                Path(cmd[cmd.index("-o") + 1]).write_text("Rapport")
            return subprocess.CompletedProcess(cmd, 0, b"", b"Logged in using ChatGPT")

        with patch.object(e.shutil, "which", return_value="codex"), patch.object(
            e.subprocess, "run", side_effect=fake
        ):
            self.assertEqual(self.run_job(provider="ChatGPT")["report"], "Rapport")

    def test_reduction(self):
        with patch.object(e, "ask", return_value="note") as ask:
            j = self.run_job(provider="Local", budget=2000, text="a" * 4100)
            self.assertEqual(ask.call_count, 4)
            self.assertEqual(j["report"], "note")

    def test_no_loop(self):
        with patch.object(e, "ask", return_value="b" * 3000):
            self.assertEqual(
                self.run_job(provider="Local", budget=2000, text="a" * 3000)["state"],
                "error",
            )

    def test_truncation(self):
        with patch.object(
            e, "endpoint", return_value={"choices": [{"finish_reason": "length"}]}
        ):
            self.assertEqual(
                self.run_job(provider="Local", model="m")["state"], "error"
            )

    def test_whisper_fallback_and_cleanup(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        def prepare(dl, data):
            path = Path(dl.params["outtmpl"]["default"].replace("%(ext)s", "wav"))
            path.write_bytes(b"test")
            return str(path)

        cpu = Mock()
        cpu.transcribe.return_value = (
            [SimpleNamespace(start=1, end=2, text="bonjour")],
            SimpleNamespace(duration=3, language="fr"),
        )
        with patch(
            "yt_dlp.YoutubeDL.YoutubeDL.extract_info", return_value={"title": "Titre"}
        ), patch("yt_dlp.YoutubeDL.YoutubeDL.prepare_filename", prepare), patch(
            "faster_whisper.WhisperModel",
            side_effect=[RuntimeError("CUDA out of memory"), cpu],
        ) as model:
            j = self.run_job(url="https://youtu.be/12345678901", text="", device="cuda")
            self.assertEqual(j["state"], "done", j["stage"])
            self.assertEqual(j["device_used"], "cpu")
            self.assertEqual(model.call_args.kwargs["compute_type"], "int8")
            self.assertFalse(Path(cpu.transcribe.call_args.args[0]).exists())

    def test_codex_requires_chatgpt(self):
        with patch.object(e.shutil, "which", return_value="codex"), patch.object(
            e.subprocess,
            "run",
            return_value=subprocess.CompletedProcess(
                [], 0, b"Logged in using an API key", b""
            ),
        ) as run:
            self.assertEqual(self.run_job(provider="ChatGPT")["state"], "error")
            run.assert_called_once()

    def test_managed_model(self):
        from unittest.mock import Mock
        import requests
        path = Path(tmp.name) / "mon modèle.gguf"
        path.touch()
        with patch.dict(os.environ, LOCAL_MODEL_PATH=str(path), LOCAL_MODEL="test",
                        LOCAL_URL="http://127.0.0.1:8080/v1", LITELLM_MASTER_KEY="secret"), patch(
            "local_server.subprocess.Popen"
        ) as launch, patch("requests.Session.get", side_effect=[
            requests.ConnectionError(), Mock(status_code=200)
        ]):
            launch.return_value.poll.return_value = None
            with local_server.local_server():
                self.assertIn(str(path), launch.call_args.args[0])
                self.assertNotIn("LITELLM_MASTER_KEY", launch.call_args.kwargs["env"])
            launch.return_value.terminate.assert_called_once()
