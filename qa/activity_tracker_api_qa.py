"""REST API QA portfolio sample using a local, in-memory activity tracker.

Automated checks: python -m unittest -v activity_tracker_api_qa.py
Manual checks: python activity_tracker_api_qa.py
  curl -i -X POST http://127.0.0.1:8765/activities -H "Content-Type: application/json" -d '{"name":"Walk"}'
  curl -i http://127.0.0.1:8765/activities/1
  curl -i -X POST http://127.0.0.1:8765/activities -H "Content-Type: application/json" -d '{"name":""}'
  curl -i http://127.0.0.1:8765/activities/999
Expected statuses in order: 201, 200, 400, 404. The first two responses
contain an activity ID and name. The last two contain a JSON error message.
"""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen


class ActivitiesAPI(BaseHTTPRequestHandler):
    def reply(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        if self.path != "/activities":
            return self.reply(404, {"error": "Activity not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        except (ValueError, UnicodeError):
            return self.reply(400, {"error": "Expected JSON"})
        name = body.get("name") if isinstance(body, dict) else None
        if not isinstance(name, str) or not name.strip():
            return self.reply(400, {"error": "Name is required"})
        identifier = str(len(self.server.activities) + 1)
        activity = {"id": int(identifier), "name": name.strip()}
        self.server.activities[identifier] = activity
        self.reply(201, activity)

    def do_GET(self):
        activity = self.server.activities.get(self.path.removeprefix("/activities/"))
        if activity is None:
            return self.reply(404, {"error": "Activity not found"})
        self.reply(200, activity)

    def log_message(self, *_args):
        return


def local_api(port):
    server = HTTPServer(("127.0.0.1", port), ActivitiesAPI)
    server.activities = {}
    return server


class ActivityAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = local_api(0)
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.worker.join()
        cls.server.server_close()

    def request(self, path, payload=None):
        if payload is None:
            request = Request(self.base_url + path)
        else:
            request = Request(
                self.base_url + path, data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"}, method="POST",
            )
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            self.assertEqual(response.headers.get_content_type(), "application/json")
            return response.status, json.load(response)

    def test_create_then_retrieve_activity(self):
        status, created = self.request("/activities", {"name": " Walk "})
        self.assertEqual(status, 201)
        self.assertIsInstance(created["id"], int)
        self.assertEqual(created["name"], "Walk")
        self.assertEqual(self.request(f"/activities/{created['id']}"), (200, created))

    def test_reject_invalid_activity_names(self):
        for payload in ({}, {"name": " "}, {"name": 123}):
            with self.subTest(payload=payload):
                self.assertEqual(self.request("/activities", payload), (400, {"error": "Name is required"}))

    def test_missing_activity(self):
        self.assertEqual(self.request("/activities/999"), (404, {"error": "Activity not found"}))


if __name__ == "__main__":
    with local_api(8765) as api:
        print("Local API ready at http://127.0.0.1:8765", flush=True)
        api.serve_forever()
