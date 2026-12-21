-- Proposed SQLite schema for a future local recording store.
-- The starter reads fixture files and runs without a database connection.
CREATE TABLE session (
    id TEXT PRIMARY KEY NOT NULL,
    platform TEXT NOT NULL CHECK (platform IN ('macos', 'windows'))
);

CREATE TABLE activity_event (
    session_id TEXT NOT NULL REFERENCES session(id),
    id TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    observed_at TEXT NOT NULL,
    app TEXT NOT NULL CHECK (app IN ('files', 'spreadsheet')),
    kind TEXT NOT NULL CHECK (kind IN (
        'app_activated', 'csv_selected', 'units_checked', 'totals_exported', 'source_copied'
    )),
    PRIMARY KEY (session_id, id),
    UNIQUE (session_id, position)
);

-- A marker starts a task that continues up to the next marker.
CREATE TABLE task_marker (
    session_id TEXT NOT NULL,
    first_event_id TEXT NOT NULL,
    label TEXT NOT NULL CHECK (length(trim(label)) BETWEEN 1 AND 80),
    PRIMARY KEY (session_id, first_event_id),
    FOREIGN KEY (session_id, first_event_id) REFERENCES activity_event(session_id, id)
);
