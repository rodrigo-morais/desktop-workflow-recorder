"""Turn a structured desktop session and task markers into a replayable plan."""

import argparse
import csv
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from playback import play, validate_plan

EXAMPLES = Path(__file__).parent / "examples"
ACTIONS = {
    "app_activated": None,
    "csv_selected": "load_csv",
    "units_checked": "validate_units",
    "totals_exported": "write_totals",
    "source_copied": "archive_copy",
}


@dataclass(frozen=True)
class Event:
    id: str
    at: datetime
    app: str
    kind: str


@dataclass
class Task:
    label: str
    events: list[Event]

    @property
    def id(self):
        return self.events[0].id


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_session(path: Path) -> list[Event]:
    session = read_json(path)
    if not isinstance(session, dict) or set(session) != {"session", "platform", "events"}:
        raise ValueError("Expected session, platform and events only.")
    if session["platform"] not in ("macos", "windows") or not isinstance(session["session"], str):
        raise ValueError("Expected a macos or windows session.")
    if not session["session"].strip() or not isinstance(session["events"], list) or not session["events"]:
        raise ValueError("Provide a session ID and at least one event.")

    seen = set()
    events = []
    for row in session["events"]:
        if not isinstance(row, dict) or set(row) != {"id", "at", "app", "kind"}:
            raise ValueError("Expected id, at, app and kind only.")
        if not all(isinstance(value, str) for value in row.values()):
            raise ValueError("Event fields must be strings.")
        event = Event(row["id"], datetime.fromisoformat(row["at"]), row["app"], row["kind"])
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", event.id) or event.id in seen:
            raise ValueError("Event IDs must be unique short identifiers.")
        if event.at.utcoffset() is None or (events and event.at < events[-1].at):
            raise ValueError("Events must be chronological with explicit time zones.")
        if event.app not in ("files", "spreadsheet") or event.kind not in ACTIONS:
            raise ValueError(f"Unsupported activity at {event.id}.")
        seen.add(event.id)
        events.append(event)
    return events


def build_graph(events: list[Event], markers: dict) -> list[Task]:
    """The first graph is a linear path. Each marker begins a new task."""
    if not isinstance(markers, dict) or not events or events[0].id not in markers:
        raise ValueError("Label the first event to start the workflow.")
    if markers.keys() - {event.id for event in events}:
        raise ValueError("A task marker references an unknown event.")
    tasks = []
    for event in events:
        if event.id in markers:
            label = markers[event.id]
            if not isinstance(label, str) or not re.fullmatch(r"[\w .,'()-]{1,80}", label) or not label.strip():
                raise ValueError(f"Invalid task label at {event.id}.")
            tasks.append(Task(label.strip(), []))
        tasks[-1].events.append(event)
    return tasks


def graph_data(tasks):
    return {
        "nodes": [
            {"id": task.id, "label": task.label, "events": [event.id for event in task.events]}
            for task in tasks
        ],
        "edges": [{"from": a.id, "to": b.id} for a, b in zip(tasks, tasks[1:])],
    }


def mermaid(tasks):
    graph = graph_data(tasks)
    lines = ["flowchart LR"]
    for node in graph["nodes"]:
        lines.append(f'  task_{node["id"]}["{node["label"]}"]')
    for edge in graph["edges"]:
        lines.append(f'  task_{edge["from"]} --> task_{edge["to"]}')
    return "\n".join(lines)


def compile_plan(tasks):
    steps = []
    for task in tasks:
        for event in task.events:
            action = ACTIONS[event.kind]
            if action is not None:
                steps.append({"task": task.label, "event": event.id, "action": action})
    plan = {"version": 1, "steps": steps}
    validate_plan(plan)
    return plan


def demo():
    tasks = build_graph(read_session(EXAMPLES / "session.json"), read_json(EXAMPLES / "labels.json"))
    print(mermaid(tasks))
    plan = compile_plan(tasks)
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        saved = directory / "plan.json"
        saved.write_text(json.dumps(plan), encoding="utf-8")
        for name in ("orders", "next_batch"):
            output = directory / name
            files = play(read_json(saved), EXAMPLES / f"{name}.csv", output)
            print(f"\n{name}.csv -> {', '.join(files)}")
            print((output / "totals.csv").read_text(encoding="utf-8"), end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="Replay a synthetic session on two batches.")
    graph = commands.add_parser("graph", help="Show the task graph.")
    graph.add_argument("--json", action="store_true", help="Include event IDs in JSON.")
    plan = commands.add_parser("plan", help="Print a reusable JSON automation.")
    for command in (graph, plan):
        command.add_argument("--session", type=Path, default=EXAMPLES / "session.json")
        command.add_argument("--labels", type=Path, default=EXAMPLES / "labels.json")
    player = commands.add_parser("play", help="Run a saved plan in a new directory.")
    player.add_argument("plan", type=Path)
    player.add_argument("source", type=Path)
    player.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "demo":
            demo()
        elif args.command == "play":
            files = play(read_json(args.plan), args.source, args.destination)
            print("Created " + ", ".join(files))
        else:
            tasks = build_graph(read_session(args.session), read_json(args.labels))
            if args.command == "plan":
                print(json.dumps(compile_plan(tasks), indent=2))
            elif args.json:
                print(json.dumps(graph_data(tasks), indent=2))
            else:
                print(mermaid(tasks))
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
