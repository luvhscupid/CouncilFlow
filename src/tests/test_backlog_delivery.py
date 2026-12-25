"""CF31-003: backlog proposals committed with a closed run reach backlog.md exactly once, even across a crash."""
import os
import threading
from pathlib import Path

from helpers import RepoCase  # first: puts src/ on sys.path
from councilflow import backlog  # noqa: E402
from councilflow.state import run_lock  # noqa: E402

POINTS = ("pending:1", "pending:2", "pending:3", "before_prepare", "prepare_torn", "after_prepare", "rename:1",
          "rename:2", "commit_torn", "after_commit")
TEXT = "- consider a Money type"


class BacklogDeliveryTests(RepoCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("CF_TEST", "CF_CRASH_AT")])

    @property
    def bl(self) -> Path:
        return self.repo / ".councilflow/lib/backlog.md"

    def count(self) -> int:
        return self.bl.read_text(encoding="utf-8").count(TEXT) if self.bl.exists() else 0

    def finalize_args(self):
        review, proposals = self.tmp / "review.md", self.tmp / "proposals.md"
        review.write_text("# Review\n", encoding="utf-8")
        proposals.write_text(TEXT + "\n", encoding="utf-8")
        return ["finalize", self.d, "--review", review, "--backlog", proposals, "--reindexed", "done"]

    def verified(self):
        self.verified_run()
        self.ok("end", self.d, "--outcome", "verified")

    def crash_finalize(self, point):
        os.environ.update(CF_TEST="1", CF_CRASH_AT=point)
        try:
            self.cf(*self.finalize_args())
        except SystemExit:
            pass
        finally:
            os.environ.pop("CF_CRASH_AT")
            os.environ.pop("CF_TEST")

    def closed_run(self):
        self.verified()
        self.crash_finalize("after_commit")
        self.assertEqual(self.run_json()["state"], "CLOSED")
        self.assertFalse(self.bl.exists())

    def test_crash_after_run_commit_is_delivered_on_next_start(self):
        self.closed_run()
        self.start()
        self.assertEqual(self.count(), 1)

    def test_crash_after_run_commit_keeps_prior_backlog_text(self):
        self.verified()
        self.bl.parent.mkdir(parents=True, exist_ok=True)
        self.bl.write_bytes(b"prior note without newline")
        self.crash_finalize("after_commit")
        self.start()
        text = self.bl.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("prior note without newline\n"))
        self.assertEqual(self.count(), 1)

    def test_every_commit_boundary_delivers_exactly_once(self):
        for point in POINTS:
            with self.subTest(point=point):
                import shutil
                shutil.rmtree(self.repo / ".councilflow", ignore_errors=True)
                self.git("checkout", "-q", "--", ".")
                self.git("clean", "-qfdx", "-e", ".councilflow")
                self.verified()
                self.crash_finalize(point)
                res = backlog.deliver_pending(self.repo)
                self.assertEqual(res["skipped"], [])
                closed = self.run_json()["state"] == "CLOSED"
                self.assertEqual(self.count(), 1 if closed else 0)
                if not closed:  # rolled back: finalize simply runs again
                    out = self.ok(*self.finalize_args())
                    self.assertEqual(out["backlog"], "delivered")
                self.assertEqual(self.count(), 1)
                backlog.deliver_pending(self.repo)
                self.assertEqual(self.count(), 1)

    def test_undecodable_proposals_never_fail_start(self):
        self.closed_run()
        (self.d / "lead/BACKLOG-PROPOSALS.md").write_bytes(b"\xff\xfe\x80 not utf-8")
        res = backlog.deliver_pending(self.repo)
        self.assertEqual(res["delivered"], [])
        self.assertEqual(len(res["skipped"]), 1)
        self.start()  # must not raise

    def test_repeated_delivery_is_idempotent(self):
        self.closed_run()
        for _ in range(3):
            backlog.deliver_pending(self.repo)
        self.assertEqual(self.count(), 1)
        with run_lock(self.d):
            self.assertFalse(backlog.deliver(self.repo, self.d))

    def test_torn_entry_keeps_prior_records_and_is_completed(self):
        self.closed_run()
        self.bl.parent.mkdir(parents=True, exist_ok=True)
        torn = f"\n## From earlier\n\nold\n\n<!-- cf-backlog:begin {self.d.name} -->\n## From {self.d.name}\n\n- consider a Mo".encode()
        self.bl.write_bytes(torn)
        self.assertEqual(backlog.deliver_pending(self.repo)["delivered"], [self.d.name])
        data = self.bl.read_bytes()
        self.assertTrue(data.startswith(torn))
        self.assertEqual(self.count(), 1)
        self.assertEqual(backlog.deliver_pending(self.repo)["delivered"], [])

    def test_legacy_entry_counts_as_delivered(self):
        self.closed_run()
        self.bl.parent.mkdir(parents=True, exist_ok=True)
        self.bl.write_text(f"\n## From {self.d.name}\n\n{TEXT}\n", encoding="utf-8")
        self.assertEqual(backlog.deliver_pending(self.repo)["delivered"], [])
        self.assertEqual(self.count(), 1)

    def test_locked_run_is_skipped_then_delivered(self):
        self.closed_run()
        with run_lock(self.d):
            res = backlog.deliver_pending(self.repo)
        self.assertEqual((res["delivered"], [s["run"] for s in res["skipped"]]), ([], [self.d.name]))
        self.assertFalse(self.bl.exists())
        self.assertEqual(backlog.deliver_pending(self.repo)["delivered"], [self.d.name])
        self.assertEqual(self.count(), 1)

    def test_concurrent_recovery_delivers_once(self):
        self.closed_run()
        gate, results = threading.Barrier(2), []

        def worker():
            gate.wait()
            results.append(backlog.deliver_pending(self.repo))

        threads = [threading.Thread(target=worker) for _ in range(2)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sum(len(r["delivered"]) for r in results), 1)
        self.assertEqual(self.count(), 1)

    def test_normal_finalize_reports_delivered(self):
        self.verified()
        out = self.ok(*self.finalize_args())
        self.assertEqual(out["backlog"], "delivered")
        text = self.bl.read_text(encoding="utf-8")
        self.assertIn(f"## From {self.d.name}\n\n{TEXT}\n", text)
        self.assertEqual(self.count(), 1)
