# ADR 018: Application projects and flat tags

The workflow/screen authoring model and Design navigation are superseded by [ADR 027](027-workflow-owned-screens.md).

Status: accepted by the user on 2026-10-25. Supersedes the organizational project/folder model in ADR 017; its source, graph, execution and Git decisions still apply.

A **project is one Benchling application**: the unit of source, dependencies, Git synchronization, immutable revisions and deployments. Pages are its screens, flows describe its behavior, and Python actions implement computations. There is no separate Workflows catalog or project membership. The existing runtime/registry `workflow_id` identifies this same application; the authoring `project_id` is the same value, not a parent container.

Projects have optional flat tags. Do not add folders, paths, organizational containers or saved filtering/grouping views now. Views can follow demonstrated needs later. Tags are workspace metadata, outside application source and Git patches. Changing tags increments the same draft version as source/name edits, checks optimistic concurrency, and preserves source bytes, Git provenance and published revisions. Archived projects are read-only, including their tags.

Local SQLite persists tags on application drafts. Existing drafts receive empty tags while retaining their identities, versions, source, Git links and history. The abandoned grouping tables, if present in development state, are unused and cannot create projects in the new catalog. No folder hierarchy is converted into tags implicitly.

The panel has a single Projects catalog, optional tags at creation, and a Settings tab containing tags and Git. CLI project create/import/ci accept repeated `--tag`; edit replaces tags with repeated `--tag` or removes them using `--clear-tags`. Local MCP uses project CRUD tools and the same versioned services as HTTP. Registry-oriented HTTP workflow paths remain aliases for the same records, rather than a separate resource hierarchy. Managed transports must explicitly enable tags; the self-hosted runtime does not depend on Cloud storage.

Tags are bounded to 20 labels of 1–40 characters. Leading/trailing whitespace is removed, duplicate labels are removed case-insensitively while retaining the first spelling, and commas/control characters are rejected. Empty tag lists clear metadata; omitted tags preserve it on update. Tags are rendered as text in the browser.
