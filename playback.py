"""Execute reviewed file actions in a new output directory."""

import csv
import io
import os
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

# File names and operations are fixed by the player. A plan supplies no commands.
REQUIRES = {
    "load_csv": set(),
    "validate_units": {"load_csv"},
    "write_totals": {"validate_units"},
    "archive_copy": {"load_csv"},
}


def validate_plan(plan):
    if not isinstance(plan, dict) or set(plan) != {"version", "steps"}:
        raise ValueError("Expected a versioned plan with steps.")
    if type(plan["version"]) is not int or plan["version"] != 1:
        raise ValueError("Unsupported plan version.")
    if not isinstance(plan["steps"], list):
        raise ValueError("Steps must be a list.")
    completed = set()
    for step in plan["steps"]:
        if not isinstance(step, dict) or set(step) != {"task", "event", "action"}:
            raise ValueError("Each step needs a task, event and action.")
        if not all(isinstance(value, str) and value.strip() for value in step.values()):
            raise ValueError("Step fields must be nonempty strings.")
        action = step["action"]
        if action not in REQUIRES or action in completed:
            raise ValueError(f"Unknown or repeated action: {action}")
        missing = REQUIRES[action] - completed
        if missing:
            raise ValueError(f"{action} requires {', '.join(sorted(missing))} first.")
        completed.add(action)
    if not completed.intersection({"write_totals", "archive_copy"}):
        raise ValueError("The workflow needs at least one output.")


def summarize(content: bytes) -> Counter:
    rows = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, None) != ["item", "units"]:
        raise ValueError("Expected the CSV header item,units.")
    totals = Counter()
    for row in rows:
        if len(row) != 2 or not row[0].strip() or not re.fullmatch(r"[0-9]+", row[1].strip()):
            raise ValueError(f"Invalid item or whole-unit quantity on line {rows.line_num}.")
        totals[row[0].strip()] += int(row[1])
    if not totals:
        raise ValueError("Expected at least one data row.")
    return totals


def play(plan: dict, source: Path, destination: Path) -> list[str]:
    validate_plan(plan)
    if os.path.lexists(destination):
        raise FileExistsError("Choose a new output directory for each run.")
    if not source.is_file():
        raise ValueError("Choose a regular input file.")

    # Use one input snapshot for both the report and the archive. Publish only
    # after every step succeeds, leaving the requested destination free on error.
    with TemporaryDirectory(dir=destination.parent) as temp:
        staging = Path(temp) / "output"
        staging.mkdir()
        for step in plan["steps"]:
            match step["action"]:
                case "load_csv":
                    content = source.read_bytes()
                case "validate_units":
                    totals = summarize(content)
                case "write_totals":
                    with (staging / "totals.csv").open("x", encoding="utf-8", newline="") as stream:
                        writer = csv.writer(stream)
                        writer.writerow(["item", "units"])
                        writer.writerows(sorted(totals.items()))
                case "archive_copy":
                    (staging / "original.csv").write_bytes(content)
        outputs = sorted(file.name for file in staging.iterdir())
        staging.rename(destination)
    return outputs
