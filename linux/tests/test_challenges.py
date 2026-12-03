import tempfile
import unittest
from pathlib import Path

from rooted.challenges import lab_action, labs_snapshot
from rooted.storage import Store


SOLUTIONS = {
    "wayfinding": ["mkdir fieldnotes", "cd case", "pwd > ../fieldnotes/location.txt"],
    "streams": ["grep ERROR logs/app.log > errors.txt", "wc -l errors.txt > error-count.txt"],
    "casework": ["mkdir -p project/input project/reports", "cp notes.txt project/input/notes.txt", "sort names.txt | uniq > project/reports/names.txt"],
    "permissions": ["chmod 600 notes.txt", "chmod 640 case/evidence.txt", "kill -TERM 120"],
    "network-map": ["ip addr > network.txt", "ip route >> network.txt", "ss -tuln >> network.txt", "dig example.com >> network.txt"],
    "hardening": ["mkdir security", "cp case/scope.txt security/scope.txt", "grep Failed logs/auth.log > security/failed-logins.txt", "chmod 600 notes.txt"],
    "evidence": ["cp case/evidence.txt case/working.txt", "sha256sum case/evidence.txt case/working.txt > case/checksums.txt"],
    "automation": ["python3 scripts/analyze.py", "git init", "git add report.json", "git commit -m 'Record verified report'"],
}


class LabStudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "progress.sqlite3"
        self.store = Store(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def action(self, mid, action, **kwargs):
        return lab_action(self.store, {"mission_id": mid, "action": action, **kwargs})

    def run_commands(self, mid, commands):
        for command in commands:
            result = self.action(mid, "command", command=command)
            self.assertEqual(result["result"]["status"], 0, (mid, command, result["result"]))
        return self.action(mid, "check")

    def test_all_missions_have_working_outcome_solutions(self):
        snapshot = labs_snapshot(self.store)
        self.assertEqual(len(snapshot["missions"]), 9)
        self.assertEqual({m["module"] for m in snapshot["missions"] if m["module"]},
                         {"fundamentals", "structure", "files", "administration", "networking", "security", "forensics", "automation"})
        for mid, commands in SOLUTIONS.items():
            with self.subTest(mission=mid):
                self.assertFalse(snapshot["states"][mid]["passed"])
                result = self.run_commands(mid, commands)
                self.assertTrue(result["state"]["passed"])
                self.assertIsNotNone(result["state"]["earned_at"])
                self.assertTrue(all(c["passed"] for c in result["state"]["checks"]))

    def test_equivalent_file_and_pipeline_solutions_are_accepted(self):
        result = self.run_commands("casework", [
            "mkdir project", "mkdir project/input", "mkdir project/reports",
            "cat notes.txt > project/input/notes.txt",
            "cat names.txt | sort | uniq > project/reports/names.txt",
        ])
        self.assertTrue(result["state"]["passed"])

    def test_matching_command_text_with_failed_outcome_does_not_pass(self):
        self.action("streams", "command", command="rm logs/app.log")
        result = self.action("streams", "command", command="grep ERROR logs/app.log > errors.txt")
        self.assertGreater(result["result"]["status"], 1)
        self.assertFalse(result["state"]["passed"])
        self.assertFalse(any(c["passed"] for c in result["state"]["checks"]))

    def test_source_mutation_fails_even_after_expected_outputs_exist(self):
        self.run_commands("streams", SOLUTIONS["streams"])
        result = self.action("streams", "command", command="echo altered > logs/app.log")
        self.assertFalse(result["state"]["passed"])
        self.assertTrue(next(c for c in result["state"]["checks"] if c["id"] == "report")["passed"])
        self.assertFalse(next(c for c in result["state"]["checks"] if c["id"] == "source")["passed"])

    def test_state_persists_and_reset_is_isolated(self):
        self.run_commands("evidence", SOLUTIONS["evidence"])
        self.action("playground", "command", command="touch my-file.txt")
        self.action("evidence", "hint")
        restarted = labs_snapshot(Store(self.path))["states"]
        self.assertTrue(restarted["evidence"]["passed"])
        self.assertEqual(restarted["evidence"]["hints_used"], 1)
        self.assertGreater(len(restarted["evidence"]["transcript"]), 0)
        result = self.action("evidence", "reset")
        self.assertFalse(result["state"]["passed"])
        self.assertEqual(result["state"]["transcript"], [])
        self.assertEqual(result["state"]["hints_used"], 0)
        self.assertIsNone(result["state"]["earned_at"])
        self.assertTrue(any(f["path"].endswith("/my-file.txt") for f in labs_snapshot(self.store)["states"]["playground"]["files"]))

    def test_progressive_hints_are_bounded(self):
        first = self.action("wayfinding", "hint")
        self.assertEqual(first["result"]["index"], 0)
        self.assertEqual(first["result"]["remaining"], 2)
        self.assertEqual(len(first["state"]["revealed_hints"]), 1)
        self.action("wayfinding", "hint")
        self.action("wayfinding", "hint")
        repeated = self.action("wayfinding", "hint")
        self.assertEqual(repeated["state"]["hints_used"], 3)
        self.assertEqual(repeated["result"]["index"], 2)
        self.assertEqual(repeated["result"]["remaining"], 0)

    def test_free_sandbox_blocks_host_execution_and_has_no_fake_completion(self):
        self.action("playground", "command", command="touch experiment.txt")
        for command in ["cat /etc/passwd", "sudo id", "python3 -c 'print(42)'", "curl https://attacker.example"]:
            with self.subTest(command=command):
                result = self.action("playground", "command", command=command)
                self.assertGreater(result["result"]["status"], 1)
                self.assertFalse(result["state"]["passed"])
        self.assertEqual(self.action("playground", "check")["state"]["checks"], [])
        self.assertFalse(labs_snapshot(self.store)["states"]["streams"]["history"])

    def test_hash_manifest_requires_correct_named_entries(self):
        self.action("evidence", "command", command="cp case/evidence.txt case/working.txt")
        self.action("evidence", "command", command="sha256sum case/evidence.txt > case/checksums.txt")
        result = self.action("evidence", "check")
        self.assertFalse(result["state"]["passed"])
        self.assertFalse(next(c for c in result["state"]["checks"] if c["id"] == "manifest")["passed"])

    def test_commit_must_match_current_report(self):
        self.run_commands("automation", SOLUTIONS["automation"])
        result = self.action("automation", "command", command="echo '{\"schema_version\":1,\"input\":\"logs/app.log\",\"lines\":5,\"errors\":2}' > report.json")
        self.assertTrue(next(c for c in result["state"]["checks"] if c["id"] == "report")["passed"])
        self.assertFalse(next(c for c in result["state"]["checks"] if c["id"] == "commit")["passed"])
        self.assertFalse(result["state"]["passed"])

    def test_bad_requests_are_rejected_without_progress(self):
        for body in [None, {}, {"mission_id": "unknown", "action": "check"},
                     {"mission_id": "streams", "action": "execute"},
                     {"mission_id": "streams", "action": "command", "command": " "},
                     {"mission_id": "streams", "action": "command", "command": "x" * 4097}]:
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    lab_action(self.store, body)
        self.assertEqual(labs_snapshot(self.store)["states"]["streams"]["commands_run"], 0)


if __name__ == "__main__":
    unittest.main()
