# Desktop Workflow Recorder and Replay

Turn a recorded desktop routine into a labeled task graph and a reusable automation. This Python starter uses a synthetic recording of a common task. Someone selects a CSV, checks quantities, exports totals by item and archives the original.

```mermaid
flowchart LR
  task_e1["Select the incoming file"]
  task_e3["Check units and export totals"]
  task_e6["Archive a copy"]
  task_e1 --> task_e3
  task_e3 --> task_e6
```

## Run the demo

From the repository root, build the image and run it offline.

```sh
docker build -t desktop-workflow-recorder:starter .
docker run --rm --network none desktop-workflow-recorder:starter
```

The demo groups seven events into three tasks, saves a plan and plays it on two synthetic batches in a temporary directory. The first batch totals 3 notebooks and 7 pencils. The next batch totals 18 envelopes and 3 folders.

## Inspect and edit the workflow

[The recording](examples/session.json) contains ordered events with an ID, time, app category and event kind. The format accepts `macos` and `windows` sessions. [Task labels](examples/labels.json) map the first event of each task to its name. For example, adding `"e5": "Export totals"` splits the export into its own task. Rebuild the image after editing the examples.

```sh
docker run --rm --network none desktop-workflow-recorder:starter graph
docker run --rm --network none desktop-workflow-recorder:starter graph --json
docker run --rm --network none desktop-workflow-recorder:starter plan
```

The graph is a linear sequence. The JSON view links each task to the original event IDs. App activations provide context. The compiler translates supported actions into a versioned plan and checks their prerequisites. Both graph and plan commands accept `--session` and `--labels` paths inside the container.

## Save a plan and replay it on a new batch

```sh
mkdir -p local
docker run --rm --network none desktop-workflow-recorder:starter plan > local/plan.json
docker run --rm --network none -v "$PWD/local:/work" desktop-workflow-recorder:starter play /work/plan.json /app/examples/next_batch.csv /work/run-1
```

Open `local/run-1/totals.csv` for the report and `local/run-1/original.csv` for the exact input copy. Each run needs a fresh output directory. The player stages the output and publishes it only after all steps succeed. The input must be a UTF-8 CSV with an `item,units` header and nonnegative whole quantities.

## Tests

```sh
docker run --rm --network none --entrypoint python desktop-workflow-recorder:starter -B -m unittest -v
```

## Development roadmap

- Build opt-in native macOS and Windows recorders with visible start and stop controls, app allowlists and local review. Capture structured actions only.
- Persist sessions and task markers using the [proposed SQLite schema](schema.sql). The current demo reads synthetic files and runs without a database connection.
- Compare multiple sessions to suggest recurring task boundaries, then let users edit the graph and confirm branches.
- Add checkpointed playback, pause and resume controls, and a per-step execution history.

## License

This project is available under the [MIT License](LICENSE).
