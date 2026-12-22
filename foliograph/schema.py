"""Forward-only SQLite migrations, including unversioned development workspaces."""

MIGRATIONS = [
    (
        "CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY,draft BLOB,manifest TEXT)",
        "CREATE TABLE IF NOT EXISTS policy(key TEXT PRIMARY KEY,decision TEXT,updated TEXT)",
        "CREATE INDEX IF NOT EXISTS by_manifest ON versions(manifest)",
        """CREATE TABLE jobs(
            id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL,
            kind TEXT NOT NULL, payload BLOB NOT NULL, created TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed','cancelled')),
            lease REAL, worker TEXT, attempts INTEGER NOT NULL DEFAULT 0, result BLOB,
            progress INTEGER NOT NULL DEFAULT 0)""",
        "CREATE INDEX job_state ON jobs(state,lease)",
        "CREATE TABLE requests(key TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, version TEXT NOT NULL REFERENCES versions(id))",
        "CREATE TABLE decisions(sequence INTEGER PRIMARY KEY, key TEXT NOT NULL, decision TEXT NOT NULL, updated TEXT NOT NULL)",
        "INSERT INTO decisions(key,decision,updated) SELECT key,decision,updated FROM policy",
    ),
    (
        "ALTER TABLE decisions ADD COLUMN project TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE decisions ADD COLUMN activity TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE decisions ADD COLUMN reason TEXT NOT NULL DEFAULT ''",
        "CREATE TABLE scopes(key TEXT NOT NULL,project TEXT NOT NULL,activity TEXT NOT NULL,decision TEXT NOT NULL,PRIMARY KEY(key,project,activity))",
        "CREATE TABLE projects(id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE)",
    ),
]


def migrate(db):
    db.execute("pragma foreign_keys=on")
    db.execute("pragma trusted_schema=off")

    def revision():
        return db.execute("pragma user_version").fetchone()[0]

    if revision() > len(MIGRATIONS):
        raise ValueError("Newer database schema")
    if revision() == len(MIGRATIONS):
        return
    db.execute("pragma journal_mode=wal")
    with db:
        db.execute("begin immediate")
        for i in range(revision(), len(MIGRATIONS)):
            for statement in MIGRATIONS[i]:
                db.execute(statement)
            db.execute(f"pragma user_version={i + 1}")
