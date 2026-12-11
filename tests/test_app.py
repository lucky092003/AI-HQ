import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.object(app, "DB", Path(self.tmp.name)/"test.sqlite3")
        p.start()
        self.addCleanup(p.stop)
        app.initialize()

    def test_company_and_task(self):
        cid = app.create_company(app.Company(name="Test"))["id"]
        self.assertEqual(len(app.agents(cid)), len(app.ROLES))
        tid = app.create(app.Task(title="Review", agent="QA", company_id=cid))["id"]
        self.assertEqual(app.tasks(cid)[0]["id"], tid)

    def test_goal_and_pause(self):
        gid = app.create_goal(app.Goal(title="Review", interval_minutes=240))["id"]
        self.assertEqual(app.tasks(1)[0]["kind"], "plan")
        app.pause_goal(gid)
        self.assertEqual(app.goals(1)[0]["enabled"], 0)

if __name__ == "__main__":
    unittest.main()
