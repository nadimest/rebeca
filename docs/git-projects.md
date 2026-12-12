# Projects, Git sync and CI

A project is one Benchling application: its pages, flows, Python actions, dependencies, Git source and release history. Use **Projects → New project** to create it, then **Settings** for tags and Git. Tags are optional flat labels. There are no folders or separate workflow containers; saved filtering/grouping views are deferred.

```sh
rebeca project --state-dir .rebeca/workspace create lab-tools \
  --name 'Lab tools' --tag plates --tag analysis
rebeca project --state-dir .rebeca/workspace edit lab-tools \
  --version 1 --tag plates --tag screening
# Clear tags with edit lab-tools --version 2 --clear-tags
```

Tags share the draft's version checks. They are workspace metadata, outside source, Git patches and immutable revisions. Omitting tags on an edit retains existing labels.

## Import a Git application

Use an existing checkout with normal Git authentication/fetching managed by your workstation or CI runner. Choose the directory containing `rebeca.yaml`, `actions.py` and `pyproject.toml`:

```sh
rebeca project --state-dir .rebeca/workspace import lab-tools \
  --name 'Lab tools' --tag plates --repository /path/to/checkout \
  --ref main --subdirectory apps/lab-tools
```

An existing draft can instead be linked using `link PROJECT_ID --version CURRENT_VERSION` with the same repository/ref/subdirectory arguments. The checkout path is an operator configuration; browser and MCP clients cannot set it. Linking records the selected commit as the merge baseline and increments the draft version. It does not replace existing draft edits.

The adapter reads committed Git objects. Working-tree changes never enter an import. Hidden paths are excluded, and symlinks/submodules, oversized files and non-UTF-8 sources are rejected. No application imports, package installation, Git hooks/filters or checkout occur. Fetch remote refs using your own Git/CI setup before syncing; the service does not store repository credentials.

After an external edit, use [project checks](project-checks.md): static validation covers helper Python syntax and handler contracts as well as the declaration. Build/test results separate successful execution from explicit behavioural assertions. A valid source check alone does not establish correct scientific results.

## Review and sync

Open **Settings** to see the imported/incoming commits, source diff and conflicts. **Sync reviewed commit** requires the displayed commit and current draft version. If the ref moves or another client edits, review again. Changes to different files merge; changes on both sides to the same file require manual resolution. A conflict leaves the draft and merge baseline untouched.

The same operations are available through MCP (`create_project`, `list_projects`, `read_project`, `update_project`, `read_design`, `update_design`, `preview_git_sync`, `sync_from_git`, `export_git_patch`) and CLI:

```sh
rebeca project --state-dir .rebeca/workspace status lab-tools
rebeca project --state-dir .rebeca/workspace sync lab-tools \
  --version 2 --commit EXACT_REVIEWED_COMMIT
rebeca project --state-dir .rebeca/workspace patch lab-tools --output lab-tools.patch
```

Apply an exported patch from its recorded base commit in the application's source subdirectory (`git apply --check` first), then commit it on a branch and open a PR through your normal process. The patch does not commit/push or create PRs. A source-map export remains available as well. Git provenance distinguishes source matching a commit from subsequent GUI/MCP edits.

## Commit-to-release CI

Use a fresh state directory for a validation/publication-only CI job, or the persistent configured workspace for release deployment. The command reads the exact selected commit, statically validates it and optionally publishes an immutable source snapshot:

```sh
rebeca project --state-dir "$RUNNER_TEMP/rebeca-application-ci" ci lab-tools \
  --repository . --ref HEAD --subdirectory examples/lab-tools \
  --name 'Lab tools' --publish --output "$RUNNER_TEMP/rebeca-receipt.json"
```

This is provider-independent; the repository's [GitHub workflow](../.github/workflows/ci.yml) demonstrates it and uploads the receipt and source snapshot. The uploaded demonstration contains only the synthetic example. No Modal credentials or compute are required for validation/publication.

Configure compute allowances on the workspace first. Add `--build --app YOUR_MODAL_APP` to explicitly build a pinned environment using the normal compute queue and the runner's Modal configuration. Add `--events examples/lab-tools/ci-events.json` to execute ordered synthetic fixture events against that release. These flags allocate paid compute. The fixture runner never configures a scientific broker; it cannot use a production scientific connection. Page-only flows use no action sandbox. Every tested event can assert its expected page. Receipts include the exact commit, source revision, runtime, environment/dependency identity and release ID when built.

Publication alone does not deploy. Add `--deploy TARGET` with successful fixtures, reviewed target/deployment versions, users and a note to activate through the same release service as the browser. Durable pipeline and stage IDs deduplicate retries. CLI/API rollback returns an audit receipt. See [the complete release pipeline](release-pipeline.md). Existing Canvases retain their release pins. Runtime changes require a newly built environment.

## Current boundary

The local panel, HTTP, stdio MCP and CLI share these project, design and Git services. Managed Postgres project metadata, remote Git-provider webhooks/credentials and automatic PR creation remain separate adapters. No remote provider sync or public hosting has been enabled by this change.
