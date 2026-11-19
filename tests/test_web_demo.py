"""Integration coverage for the local presentation's command boundary."""
import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer

from web_demo.server import Handler


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


class WebDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def request(self, method, path, payload=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=35)
        body = json.dumps(payload) if payload is not None else None
        request_headers = {"Content-Type": "application/json"}
        request_headers.update(headers or {})
        try:
            connection.request(method, path, body=body, headers=request_headers)
            response = connection.getresponse()
            return response.status, response.read().decode("utf-8")
        finally:
            connection.close()

    def test_home_contains_requested_group_and_sequence(self):
        status, page = self.request("GET", "/")
        self.assertEqual(status, 200)
        for name in ("LIU Sin Chun", "MOK Ka Kit", "YUEN Yiu Yeung"):
            self.assertIn(name, page)
        positions = [page.index('id="' + name + '"') for name in ("intro", "grading", "traces", "experiments")]
        self.assertEqual(positions, sorted(positions))

    def test_experiments_include_all_520_recorded_runs(self):
        status, body = self.request("GET", "/api/presentation")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(len(data["experiments"]), 4)
        rows = [row for experiment in data["experiments"].values() for row in experiment]
        self.assertEqual(sum(int(row["runs"]) for row in rows), 520)
        self.assertTrue(all(row["runs"] == row["ok"] for row in rows))
        self.assertIn("--seed 264 --trace", data["commands"]["trace_gbn"])
        self.assertIn("--seed 251 --trace", data["commands"]["trace_sr"])

    def test_all_four_live_commands_and_rehearsals_agree(self):
        for job in ("grade_gbn", "grade_sr", "trace_gbn", "trace_sr"):
            with self.subTest(job=job):
                status, body = self.request("POST", "/api/run", {"job": job})
                self.assertEqual(status, 200)
                events = [json.loads(line) for line in body.splitlines()]
                self.assertEqual(events[0]["type"], "start")
                self.assertEqual(events[-1], {"type": "done", "exit_code": 0, "timed_out": False})
                output = "\n".join(event["line"] for event in events if event["type"] == "line")
                self.assertIn("ALL SCENARIOS PASSED" if job.startswith("grade") else "4/4 delivered", output)
                saved_status, saved_body = self.request("GET", "/api/recording/" + job)
                self.assertEqual(saved_status, 200)
                saved = json.loads(saved_body)
                self.assertEqual(saved["source"], "Saved rehearsal")
                self.assertEqual(output.strip(), saved["output"].strip())

    def test_rejects_arbitrary_commands_and_bad_payloads(self):
        for payload in ({"job": "python -c print(123)"}, {"job": ["grade_gbn"]}, [], {"job": "../grade.py"}):
            with self.subTest(payload=payload):
                status, body = self.request("POST", "/api/run", payload)
                self.assertEqual(status, 400)
                self.assertIn("error", json.loads(body))

    def test_rejects_foreign_origins_and_hosts(self):
        status, _ = self.request("POST", "/api/run", {"job": "grade_gbn"}, {"Origin": "https://example.com"})
        self.assertEqual(status, 403)
        status, _ = self.request("GET", "/", headers={"Host": "example.com"})
        self.assertEqual(status, 403)

    def test_does_not_serve_repository_or_server_source(self):
        for path in ("/../README.md", "/server.py", "/.git/config", "/api/recording/../server.py"):
            with self.subTest(path=path):
                status, _ = self.request("GET", path)
                self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
