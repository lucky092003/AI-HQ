import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

import app
import delivery
import repository_tools


PATCH = """diff --git a/value.txt b/value.txt
--- a/value.txt
+++ b/value.txt
@@ -1 +1 @@
-before
+after
"""


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.checkouts = self.root / "checkouts"
        delivery.run(["git", "init", "-b", "main"], self.source)
        (self.source / "value.txt").write_text("before\n", encoding="utf-8")
        delivery.run(["git", "add", "value.txt"], self.source)
        delivery.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                      "commit", "-m", "Initial"], self.source)
        self.enterContext(patch.object(app, "DB", self.root / "test.sqlite3"))
        self.enterContext(patch.object(app, "DELIVERY_ROOT", self.checkouts))
        self.test_argv = [sys.executable, "-c", "from pathlib import Path; assert Path('value.txt').read_text().strip() == 'after'; print('tests passed')"]
        self.enterContext(patch.object(delivery, "configuration", side_effect=lambda: ("example/project", "main", self.test_argv)))
        self.enterContext(patch.object(delivery, "run_adapter", return_value=PATCH))
        app.initialize()

    def prepare(self):
        real_prepare = delivery.prepare
        with patch.object(delivery, "prepare", side_effect=lambda title, **kwargs: real_prepare(title, clone_url=str(self.source), **kwargs)):
            task = app.queue_delivery(app.DeliveryRequest(title="Update value.txt"))
            app.execute(task["id"])
        return task["id"]

    def test_commit_review_and_publish_retry(self):
        task_id = self.prepare()
        task = app.tasks()[0]
        self.assertEqual(task["status"], "awaiting_approval", task["result"])
        proposal = app.delivery_proposal(task_id)
        self.assertIn("+after", proposal["diff"])
        self.assertIn("tests passed", proposal["test_log"])
        with self.assertRaises(HTTPException) as rejected:
            app.decide_delivery(task_id, app.DeliveryDecision(commit="0" * 40, approve=True))
        self.assertEqual(rejected.exception.status_code, 409)
        with patch.object(delivery, "publish", side_effect=[RuntimeError("offline"), "https://github.com/example/project/pull/1"]) as publish:
            app.publish_delivery(task_id)
            publish.assert_not_called()
            for expected in ("publish_failed", "completed"):
                app.decide_delivery(task_id, app.DeliveryDecision(commit=proposal["commit"], approve=True))
                app.publish_delivery(task_id)
                self.assertEqual(app.tasks()[0]["status"], expected)
            self.assertEqual(publish.call_args.args[0]["commit"], proposal["commit"])
        self.assertEqual((self.source / "value.txt").read_text(encoding="utf-8").strip(), "before")

    def test_failed_tests_block_approval(self):
        self.test_argv = [sys.executable, "-c", "raise SystemExit(2)"]
        task_id = self.prepare()
        self.assertEqual(app.tasks()[0]["status"], "failed")
        self.assertFalse(list(self.checkouts.iterdir()))
        with self.assertRaises(HTTPException):
            app.delivery_proposal(task_id)

    def test_company_goal_waits_for_specialist_and_passes_findings_to_codex(self):
        app.create_goal(app.Goal(title="Update value.txt", deliver_code=True))
        planner = app.tasks()[0]
        responses = [
            io.BytesIO(json.dumps({"message": {"content": '[{"agent":"QA","title":"Check expected value"}]'}}).encode()),
            io.BytesIO(b'{"message":{"content":"The file must contain after."}}'),
        ]
        with patch.object(app.urllib.request, "urlopen", side_effect=responses):
            app.execute(planner["id"])
            task, specialist, _ = app.tasks()
            self.assertTrue(task["waiting_for_specialists"])
            with app.closing(app.connect()) as db:
                self.assertEqual(app.next_task(db)["id"], specialist["id"])
            app.execute(specialist["id"])
        with app.closing(app.connect()) as db:
            self.assertEqual(app.next_task(db)["id"], task["id"])
        real_prepare = delivery.prepare
        with patch.object(delivery, "prepare", side_effect=lambda title, **kwargs: real_prepare(title, clone_url=str(self.source), **kwargs)):
            app.execute(task["id"])
        self.assertIn("The file must contain after.", delivery.run_adapter.call_args.args[1])
        self.assertEqual(app.tasks()[0]["status"], "awaiting_approval")

    def test_publisher_rejects_changed_destination(self):
        task_id = self.prepare()
        proposal = app.delivery_proposal(task_id)
        checkout, = self.checkouts.iterdir()
        with self.assertRaisesRegex((ValueError, RuntimeError), "destination changed|GitHub CLI"):
            repository_tools.publish_draft(checkout, proposal["branch"], "Change", "Body", proposal["commit"],
                                           repository=proposal["repository"], base=proposal["base"])
