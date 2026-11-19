#!/usr/bin/env python3
"""Local presentation: python web_demo/server.py [--port 8765]."""
import argparse
import csv
import json
import mimetypes
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXPERIMENTS = ("exp1_loss", "exp2_window", "exp3_workload", "exp4_timeout")
COMMANDS = {
    "grade_gbn": ["grade.py", "student.gbn"],
    "grade_sr": ["grade.py", "student.sr"],
    "trace_gbn": ["run.py", "student.gbn", "--loss", "0.2", "--corrupt", "0.2", "-n", "4", "--seed", "264", "--trace"],
    "trace_sr": ["run.py", "student.sr", "--loss", "0.2", "--corrupt", "0.2", "-n", "4", "--seed", "251", "--trace"],
}
PUBLIC_FILES = {
    "/": HERE / "index.html",
    "/app.js": HERE / "app.js",
    "/styles.css": HERE / "styles.css",
    **{f"/assets/{name}.{ext}": ROOT / "output" / "experiments" / f"{name}.{ext}"
       for name in EXPERIMENTS for ext in ("png", "csv")},
}
RUN_LOCK = threading.Lock()


def presentation_data():
    experiments = {}
    for name in EXPERIMENTS:
        with (ROOT / "output" / "experiments" / f"{name}.csv").open(newline="", encoding="utf-8") as source:
            experiments[name] = list(csv.DictReader(source))
    return {"experiments": experiments,
            "commands": {key: "python " + " ".join(args) for key, args in COMMANDS.items()}}


class Handler(BaseHTTPRequestHandler):
    def allowed_host(self):
        return self.headers.get("Host") in {
            f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"
        }

    def reply(self, status, body, content_type="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.allowed_host():
            return self.reply(403, {"error": "Use the localhost address printed by the server."})
        path = urlsplit(self.path).path
        if path == "/api/presentation":
            try:
                return self.reply(200, presentation_data())
            except (OSError, csv.Error):
                return self.reply(500, {"error": "Experiment CSV files could not be read. Restore output/experiments and retry."})
        if path.startswith("/api/recording/"):
            job = path[len("/api/recording/"):]
            if job not in COMMANDS:
                return self.reply(404, {"error": "Unknown recording."})
            try:
                output = (HERE / "recordings" / f"{job}.txt").read_text(encoding="utf-8")
            except OSError:
                return self.reply(404, {"error": "Saved rehearsal is unavailable. Run the command live."})
            return self.reply(200, {"output": output, "source": "Saved rehearsal", "command": "python " + " ".join(COMMANDS[job])})
        file = PUBLIC_FILES.get(path)
        if file is None or not file.is_file():
            return self.reply(404, {"error": "Not found."})
        mime = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if file.suffix in (".html", ".js", ".css", ".csv"):
            mime += "; charset=utf-8"
        return self.reply(200, file.read_bytes(), mime)

    def do_POST(self):
        if not self.allowed_host():
            return self.reply(403, {"error": "Invalid local host."})
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{self.headers.get('Host')}":
            return self.reply(403, {"error": "Commands must be started from this local demo."})
        if urlsplit(self.path).path != "/api/run":
            return self.reply(404, {"error": "Not found."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 256:
                raise ValueError("Invalid request size")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict) or not isinstance(payload.get("job"), str):
                raise ValueError("Invalid command")
            job = payload["job"]
            if job not in COMMANDS:
                raise ValueError("Unknown command")
        except (ValueError, UnicodeDecodeError):
            return self.reply(400, {"error": "Choose one of the four presentation commands."})
        if not RUN_LOCK.acquire(blocking=False):
            return self.reply(409, {"error": "Another command is running. Please wait for it to finish."})
        process = None
        timeout = None
        timed_out = threading.Event()
        try:
            process = subprocess.Popen(
                [sys.executable, "-u", *COMMANDS[job]], cwd=ROOT,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", shell=False,
            )
            def stop_after_timeout():
                timed_out.set()
                if process.poll() is None:
                    process.kill()
            timeout = threading.Timer(30, stop_after_timeout)
            timeout.daemon = True
            timeout.start()
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Connection", "close")
            self.end_headers()
            self.emit({"type": "start", "command": "python " + " ".join(COMMANDS[job])})
            for line in process.stdout:
                self.emit({"type": "line", "line": line.rstrip("\r\n")})
            code = process.wait()
            self.emit({"type": "done", "exit_code": code, "timed_out": timed_out.is_set()})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except OSError:
            if process is None:
                self.reply(500, {"error": "Python could not start. Check the local terminal."})
        finally:
            if timeout:
                timeout.cancel()
            if process:
                if process.poll() is None:
                    process.kill()
                process.wait()
                process.stdout.close()
            RUN_LOCK.release()

    def emit(self, event):
        self.wfile.write((json.dumps(event) + "\n").encode("utf-8"))
        self.wfile.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as error:
        parser.exit(1, f"Could not start the demo: {error}. Try --port 8766.\n")
    print(f"Reliable Data Transfer presentation: http://127.0.0.1:{server.server_port}", flush=True)
    print("Press Ctrl+C to stop. The four demo commands run with this Python interpreter.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
