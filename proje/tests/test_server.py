import json
import os
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from core.server import FlowServer


class FlowServerAccountIsolationTests(unittest.TestCase):
    def setUp(self):
        self.server = FlowServer(0)
        self.port = self.server._srv.server_address[1]
        self.server.port = self.port
        self.server.start()
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.server._srv.shutdown()
        self.server._srv.server_close()
        self.temp_dir.cleanup()

    def url(self, path, account, run_id, **params):
        query = {"account": account, "run_id": run_id, **params}
        return f"http://127.0.0.1:{self.port}{path}?{urlencode(query)}"

    def test_tasks_results_and_files_are_scoped_to_account_and_run(self):
        kaplan_file = os.path.join(self.temp_dir.name, "kaplan.jpg")
        sezer_file = os.path.join(self.temp_dir.name, "sezer.jpg")
        with open(kaplan_file, "wb") as file:
            file.write(b"kaplan image")
        with open(sezer_file, "wb") as file:
            file.write(b"sezer image")

        self.server.set_task(
            {"type": "video", "jobs": [{"image_path": kaplan_file}]},
            "kaplan",
            "run-1",
        )
        self.server.set_task(
            {"type": "video", "jobs": [{"image_path": sezer_file}]},
            "Sezer",
            "run-1",
        )

        with urlopen(self.url("/task", "kaplan", "run-1")) as response:
            self.assertEqual(json.load(response)["jobs"][0]["image_path"], kaplan_file)
        with urlopen(self.url("/task", "Sezer", "run-1")) as response:
            self.assertEqual(json.load(response)["jobs"][0]["image_path"], sezer_file)
        with self.assertRaises(HTTPError) as missing:
            urlopen(self.url("/task", "kaplan", "other-run"))
        self.assertEqual(missing.exception.code, 404)

        with urlopen(self.url("/file", "kaplan", "run-1", p=kaplan_file)) as response:
            self.assertEqual(response.read(), b"kaplan image")
        with self.assertRaises(HTTPError) as forbidden:
            urlopen(self.url("/file", "Sezer", "run-1", p=kaplan_file))
        self.assertEqual(forbidden.exception.code, 403)

        request = Request(
            self.url("/result", "kaplan", "run-1"),
            data=json.dumps({"ok": True, "started_jobs": 1, "total_jobs": 1}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request) as response:
            self.assertEqual(response.status, 200)

        self.assertTrue(self.server.wait_done("kaplan", "run-1", 0.1))
        self.assertFalse(self.server.wait_done("Sezer", "run-1", 0.1))
        self.assertTrue(self.server.get_result("kaplan", "run-1")["ok"])
        self.assertIsNone(self.server.get_result("Sezer", "run-1"))


if __name__ == "__main__":
    unittest.main()
