# ADR 002: Events, state, and jobs

Status: local development persistence implemented; hosted persistence remains proposed.

The Benchling adapter verifies ingress using the documented mechanism and normalizes events before dispatch. Identity is resolved from trusted installation records, not accepted solely from user-supplied identifiers.

Hosted state keys must include authenticated tenant, installation, app, and Canvas identifiers. Hosted durability must not rely on container-local files. Local development uses an optional SQLite checkpoint store, scoped to one app definition and resolved source path, with a single runtime owner. It is a development implementation of StateStore; cloud concurrency and storage contracts require further design.

Duplicate delivery must not repeat scientific side effects. Record event identity and action/job identity durably; determine actual identifiers and retry behavior during the spike. External submission needs an idempotency key or a documented reconciliation strategy. Deduplicating webhook ingress alone does not guarantee exactly-once execution.

Long actions return a job reference and progress state; completion updates the Canvas. Specify retries, timeouts, failure display, and recovery after a worker restart. Choose storage and scheduling after measuring the minimal live path.

Local checkpoints atomically save session state, completed-event records, Canvas updates, and job records. Submission is committed before the worker starts, and the running transition is committed before business logic executes. Process interruption recovers queued/running jobs as interrupted, retains event/job identities, and does not automatically rerun code. A clean shutdown waits for local jobs. No exactly-once external execution guarantee is implied: a crash after an external effect but before a checkpoint still needs reconciliation.

The SQLite adapter stores a versioned full-state JSON checkpoint. It uses transactions for commits and an exclusive OS owner lock for the runtime lifetime. It is intended for small local projects on macOS/Linux, not horizontally scaled deployment. [Python SQLite documentation](https://docs.python.org/3.12/library/sqlite3.html), [file locking documentation](https://docs.python.org/3.12/library/fcntl.html)
