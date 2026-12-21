import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playback import play, validate_plan
from workflow import EXAMPLES, build_graph, compile_plan, graph_data, read_json, read_session


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.events = read_session(EXAMPLES / "session.json")
        self.tasks = build_graph(self.events, read_json(EXAMPLES / "labels.json"))
        self.plan = compile_plan(self.tasks)

    def test_graph_keeps_context_but_only_actions_run(self):
        graph = graph_data(self.tasks)
        self.assertEqual(graph["nodes"][1]["events"], ["e3", "e4", "e5"])
        self.assertEqual(graph["edges"], [{"from": "e1", "to": "e3"}, {"from": "e3", "to": "e6"}])
        self.assertEqual([step["event"] for step in self.plan["steps"]], ["e2", "e4", "e5", "e7"])

    def test_windows_trace_can_be_regrouped(self):
        session = read_json(EXAMPLES / "session.json")
        session["platform"] = "windows"
        path = self.root / "recording.json"
        path.write_text(json.dumps(session))
        graph = build_graph(read_session(path), {"e1": "Prepare", "e5": "Publish"})
        self.assertEqual(compile_plan(graph)["steps"][2]["task"], "Publish")
        with self.assertRaises(ValueError):
            build_graph(self.events, {"e1": "Prepare", "unknown": "Publish"})

    def test_rejects_unexpected_event_fields_and_duplicates(self):
        path = self.root / "recording.json"
        for change in ({"extra": "unexpected"}, {"id": "e1"}, {"at": "2026-01-05T08:00:00Z"}):
            session = read_json(EXAMPLES / "session.json")
            session["events"][1].update(change)
            path.write_text(json.dumps(session))
            with self.subTest(change=change), self.assertRaises(ValueError):
                read_session(path)

    def test_plan_reuses_actions_on_new_input_and_protects_prior_runs(self):
        source = EXAMPLES / "next_batch.csv"
        output = self.root / "run"
        play(self.plan, source, output)
        self.assertEqual((output / "totals.csv").read_text(), "item,units\nEnvelope,18\nFolder,3\n")
        self.assertEqual((output / "original.csv").read_bytes(), source.read_bytes())
        with self.assertRaises(FileExistsError):
            play(self.plan, EXAMPLES / "orders.csv", output)
        self.assertEqual((output / "original.csv").read_bytes(), source.read_bytes())

    def test_failed_archive_leaves_no_partial_report_and_can_be_retried(self):
        source = EXAMPLES / "orders.csv"
        output = self.root / "run"
        with patch.object(Path, "write_bytes", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                play(self.plan, source, output)
        self.assertEqual(list(self.root.iterdir()), [])
        play(self.plan, source, output)
        self.assertEqual((output / "totals.csv").read_text(), "item,units\nNotebook,3\nPencil,7\n")

    def test_rejects_invalid_steps_before_playing(self):
        steps = self.plan["steps"]
        for invalid in (steps[1:], steps + steps, [{**steps[0], "action": "unknown"}]):
            with self.subTest(steps=invalid), self.assertRaises(ValueError):
                validate_plan({"version": 1, "steps": invalid})

    def test_invalid_csv_produces_no_output(self):
        source = self.root / "bad.csv"
        source.write_text("item,units\nPencil,-1\n")
        with self.assertRaises(ValueError):
            play(self.plan, source, self.root / "run")
        self.assertFalse((self.root / "run").exists())
