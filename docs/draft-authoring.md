# Local draft authoring services

These Python services are also available through optional [local HTTP and stdio MCP adapters](authoring-transports.md). Existing `rebeca workflow publish/deploy/list` commands keep their behavior. The new draft store is local and single-workspace; do not expose it to untrusted remote clients without authorization.

```python
from pathlib import Path
from rebeca.authoring import DraftStore, PublicationService

store = DraftStore(Path(".rebeca/drafts.sqlite3"))
publication = PublicationService(Path(".rebeca/launcher"))
try:
    project = Path("examples/third-workflow")
    files = {
        name: (project / name).read_text()
        for name in ("rebeca.yaml", "actions.py", "pyproject.toml")
    }
    draft = store.create("third", "Third workflow", files)
    result = store.validate("third")  # AST/schema only, never executes Python
    if result["valid"]:
        revision = store.publish("third", draft["version"], publication)
        print(revision)
finally:
    publication.close()
    store.close()
```

`create` refuses an existing identity. `read` returns source and version; `list` omits archived drafts unless requested. `update(id, expected_version, name=..., files=...)` replaces the complete supplied file map, preserving files if omitted. `export` returns a detached file map; `create` can import it into a new identity. Draft source can be temporarily invalid during editing.

`DraftError.code` distinguishes `conflict`, `not_found`, `already_exists`, `archived`, invalid paths/source/versions and size limits. On conflict, reload and reconcile instead of blindly retrying. Validation diagnostics include locations when available. Publication still raises the existing structural validation exceptions for invalid projects.

`archive(id, expected_version)` retains source, published snapshots and deployments. It prevents further edits/publication of that draft. It does not disable existing deployments or remove them from the Canvas selector in this slice. Deletion, restore/unarchive and hosted lifecycle policy are deferred.

See [ADR 007](decisions/007-authoring-services.md) for limits, transaction behavior and future transport/execution contracts.
