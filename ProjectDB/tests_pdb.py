import os
import tempfile
import unittest

import projectdb as P


class PdbTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.conn = P.connect(os.path.join(self.dir, "t.db"))

    def test_add_and_status(self):
        i = P.add_item(self.conn, "task", "Do thing")
        P.set_status(self.conn, i, "done", "ok")
        row = self.conn.execute("SELECT * FROM items WHERE id=?", (i,)).fetchone()
        self.assertEqual(row["status"], "done")
        self.assertIsNotNone(row["closed_at"])
        ev = self.conn.execute("SELECT * FROM item_events WHERE item_id=? ORDER BY id", (i,)).fetchall()
        self.assertEqual([e["new_status"] for e in ev], ["todo", "done"])

    def test_bug_and_report(self):
        P.add_bug(self.conn, "Crash", steps="a", cause="b", fix="c")
        P.add_change(self.conn, "fixed crash", "x.ts")
        P.add_session(self.conn, "did stuff")
        out = P.report(self.conn, os.path.join(self.dir, "r.md"))
        self.assertIn("Crash", out)
        self.assertIn("did stuff", out)
        self.assertIn("fixed crash", out)

    def test_missing_item(self):
        with self.assertRaises(KeyError):
            P.set_status(self.conn, 99, "done")


if __name__ == "__main__":
    unittest.main()
