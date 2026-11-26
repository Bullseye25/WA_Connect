CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL CHECK (type IN ('task','bug','feature')),
  title TEXT NOT NULL,
  description TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo','in_progress','done','wontfix')),
  priority TEXT DEFAULT 'medium',
  component TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  closed_at TEXT
);
CREATE TABLE IF NOT EXISTS item_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id INTEGER NOT NULL REFERENCES items(id),
  ts TEXT NOT NULL,
  note TEXT DEFAULT '',
  old_status TEXT,
  new_status TEXT
);
CREATE TABLE IF NOT EXISTS bug_details (
  item_id INTEGER PRIMARY KEY REFERENCES items(id),
  steps_to_reproduce TEXT DEFAULT '',
  root_cause TEXT DEFAULT '',
  fix_summary TEXT DEFAULT '',
  files_changed TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS changes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  summary TEXT NOT NULL,
  files TEXT DEFAULT '',
  item_id INTEGER REFERENCES items(id)
);
CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  summary TEXT NOT NULL
);
