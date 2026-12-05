import copy
import unittest

from rooted.studios import studio_action, studio_manifest


def permissions(owner=(True, True, False), group=(True, False, False), other=(False, False, False)):
    return {name: dict(zip(("read", "write", "execute"), bits))
            for name, bits in zip(("owner", "group", "other"), (owner, group, other))}


class PermissionStudioTests(unittest.TestCase):
    def test_preview_does_not_reveal_calculated_answer(self):
        response = studio_action({"studio": "permissions"})
        self.assertFalse(response["revealed"])
        self.assertIsNone(response["result"])
        self.assertIsNone(response["prediction"])
        self.assertEqual(response["question"]["type"], "mode")
        self.assertNotIn("expected", response["question"])

    def test_real_permission_calculation_and_correct_prediction(self):
        response = studio_action({"studio": "permissions", "action": "predict", "prediction": "640"})
        self.assertTrue(response["prediction"]["correct"])
        self.assertEqual(response["result"]["mode"], "640")
        self.assertEqual(response["result"]["symbolic"], "-rw-r-----")
        self.assertEqual([group["digit"] for group in response["result"]["groups"]], [6, 4, 0])

    def test_wrong_prediction_still_reveals_explanation(self):
        response = studio_action({"studio": "permissions", "action": "predict", "prediction": "777"})
        self.assertFalse(response["prediction"]["correct"])
        self.assertEqual(response["prediction"]["expected"], "640")
        self.assertTrue(response["revealed"])
        self.assertIn("Read = 4", response["prediction"]["explanation"])

    def test_directory_actions_distinguish_traversal_and_entry_changes(self):
        body = {"studio": "permissions", "action": "predict", "resource": "directory",
                "permissions": permissions(owner=(True, True, False), group=(False, True, True)), "prediction": "630"}
        response = studio_action(body)
        self.assertTrue(response["prediction"]["correct"])
        self.assertEqual(response["result"]["symbolic"], "drw--wx---")
        groups = response["result"]["groups"]
        self.assertTrue(any("insufficient" in action for action in groups[0]["actions"]))
        self.assertFalse(any("create or remove" in action for action in groups[0]["actions"]))
        self.assertTrue(any("create or remove" in action for action in groups[1]["actions"]))
        self.assertIn("containing directory", response["result"]["caveat"])

    def test_invalid_nested_permissions_and_octal_prediction_rejected(self):
        bad = permissions()
        bad["owner"]["read"] = 1
        for body in [
            {"studio": "permissions", "permissions": bad},
            {"studio": "permissions", "permissions": {"owner": {}}},
            {"studio": "permissions", "resource": "device"},
            {"studio": "permissions", "action": "predict", "prediction": "999"},
            {"studio": "permissions", "action": "predict", "prediction": "64"},
        ]:
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    studio_action(body)


class PipelineStudioTests(unittest.TestCase):
    def result(self, prediction="3", **configuration):
        return studio_action({"studio": "pipeline", "action": "predict", "prediction": prediction, **configuration})

    def test_literal_filter_produces_each_stage_and_bounded_output(self):
        response = self.result()
        self.assertTrue(response["prediction"]["correct"])
        result = response["result"]
        self.assertEqual(result["wc_count"], 3)
        self.assertEqual([stage["id"] for stage in result["stages"]], ["source", "filter"])
        self.assertEqual(result["final_output"], "ERROR timeout\nERROR disk full\nERROR timeout\n")
        self.assertEqual(result["stages"][1]["input"], result["stages"][0]["output"])
        self.assertEqual(result["stages"][1]["output_newlines"], 3)
        self.assertIn("grep -F", result["command"])

    def test_uniq_only_removes_adjacent_duplicates_and_sort_changes_that(self):
        plain = self.result(unique=True)["result"]
        sorted_result = self.result(prediction="2", unique=True, sort=True)["result"]
        self.assertEqual(plain["wc_count"], 3)
        self.assertEqual(sorted_result["wc_count"], 2)
        self.assertEqual(sorted_result["final_output"], "ERROR disk full\nERROR timeout\n")
        self.assertEqual([stage["id"] for stage in sorted_result["stages"]], ["source", "filter", "sort", "unique"])

    def test_wc_counts_newlines_not_visual_records(self):
        response = self.result(prediction="1", input="first\nlast", filter=False, count=True)
        self.assertTrue(response["prediction"]["correct"])
        self.assertEqual(response["result"]["final_output"], "1\n")
        self.assertEqual(response["result"]["wc_count"], 1)
        filtered = self.result(prediction="2", input="first\nlast", pattern="", count=True)
        self.assertEqual(filtered["result"]["final_output"], "2\n")

    def test_redirection_is_a_sink_instead_of_another_processing_stage(self):
        response = self.result(destination="file", count=True)
        result = response["result"]
        self.assertEqual(result["terminal_output"], "")
        self.assertEqual(result["virtual_file"], {"name": "report.txt", "contents": "3\n"})
        self.assertTrue(result["command"].endswith(" > report.txt"))
        self.assertNotIn("redirect", [stage["id"] for stage in result["stages"]])
        self.assertIn("overwrites", result["explanation"])

    def test_case_filter_inversion_and_shell_like_text_stay_data(self):
        response = self.result(prediction="1", input="Error one\nINFO ok\nerror two\n", ignore_case=True, invert=True)
        self.assertEqual(response["result"]["final_output"], "INFO ok\n")
        literal = self.result(prediction="1", input="$(id)\nother\n", pattern="$(id)")
        self.assertEqual(literal["result"]["final_output"], "$(id)\n")
        self.assertIn("'$(id)'", literal["result"]["command"])

    def test_empty_input_and_literal_not_regex_matching(self):
        empty = self.result(prediction="0", input="", count=True)
        self.assertEqual(empty["result"]["final_output"], "0\n")
        literal = self.result(prediction="1", input="a.b\naxb\n", pattern="a.b")
        self.assertEqual(literal["result"]["final_output"], "a.b\n")

    def test_line_separator_is_lf_not_every_unicode_line_break(self):
        response = self.result(prediction="1", input="one\u2028two\n", filter=False)
        self.assertEqual(response["result"]["wc_count"], 1)
        self.assertEqual(response["result"]["final_output"], "one\u2028two\n")

    def test_input_bounds_and_types(self):
        for configuration in [
            {"input": "x" * 8001}, {"input": "x\n" * 201}, {"pattern": "a" * 129},
            {"count": 1}, {"destination": "host-file"}, {"prediction": "-1"},
            {"prediction": "1.0"}, {"input": "\x00"},
        ]:
            with self.subTest(configuration=configuration):
                with self.assertRaises(ValueError):
                    self.result(**configuration)


class NetworkStudioTests(unittest.TestCase):
    def test_every_scenario_has_a_server_checked_prediction(self):
        for scenario, expected in [("healthy", "none"), ("dns", "dns"), ("tcp", "tcp"), ("tls", "tls"), ("http", "http")]:
            with self.subTest(scenario=scenario):
                response = studio_action({"studio": "network", "scenario": scenario, "action": "predict", "prediction": expected})
                self.assertTrue(response["prediction"]["correct"])
                self.assertEqual(response["prediction"]["expected"], expected)
                self.assertEqual(len(response["result"]["steps"]), 4)
                self.assertIn("HTTP/3", response["result"]["caveat"])

    def test_first_failure_blocks_later_steps(self):
        for scenario, failure in [("dns", 0), ("tcp", 1), ("tls", 2)]:
            response = studio_action({"studio": "network", "scenario": scenario, "action": "predict", "prediction": scenario})
            steps = response["result"]["steps"]
            self.assertEqual(steps[failure]["status"], "failed")
            for step in steps[failure + 1:]:
                self.assertEqual(step["status"], "blocked")
                self.assertFalse(step["attempted"])
                self.assertIn("No packets", step["packet"])

    def test_http_404_is_a_response_not_a_transport_failure(self):
        response = studio_action({"studio": "network", "scenario": "http", "action": "predict", "prediction": "dns", "step": "http"})
        self.assertFalse(response["prediction"]["correct"])
        self.assertTrue(all(step["attempted"] for step in response["result"]["steps"]))
        self.assertEqual(response["result"]["steps"][-1]["status"], "responded")
        self.assertIn("404 Not Found", response["result"]["steps"][-1]["packet"])
        self.assertIn("application response", response["prediction"]["explanation"])

    def test_network_preview_leaves_results_hidden_and_invalid_choices_fail(self):
        preview = studio_action({"studio": "network", "scenario": "tls", "step": "tcp"})
        self.assertIsNone(preview["result"])
        self.assertEqual(preview["question"]["type"], "choice")
        for body in [
            {"studio": "network", "scenario": []},
            {"studio": "network", "step": {}},
            {"studio": "network", "scenario": "unknown"},
            {"studio": "network", "action": "predict", "prediction": "ip"},
        ]:
            with self.assertRaises(ValueError):
                studio_action(body)


class StudioManifestTests(unittest.TestCase):
    def test_defaults_are_independent_copies_and_all_studios_preview(self):
        manifest = studio_manifest()
        self.assertEqual({studio["id"] for studio in manifest["studios"]}, {"permissions", "pipeline", "network"})
        for studio in manifest["studios"]:
            response = studio_action({"studio": studio["id"], **copy.deepcopy(studio["defaults"])})
            self.assertFalse(response["revealed"])
        manifest["studios"][0]["defaults"]["permissions"]["owner"]["read"] = False
        self.assertTrue(studio_manifest()["studios"][0]["defaults"]["permissions"]["owner"]["read"])

    def test_unknown_actions_and_studios_rejected(self):
        for body in [None, [], {}, {"studio": "unknown"}, {"studio": "pipeline", "action": "execute"}]:
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    studio_action(body)


if __name__ == "__main__":
    unittest.main()
