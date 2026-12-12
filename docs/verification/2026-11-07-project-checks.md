# Project structure, execution and behavioural checks — 2026-11-07

Scope: the shared source contract, local webapp, fresh official stdio MCP transport, Git round trip and explicitly admitted compute fixture protocol. Synthetic dilution source and inputs only. This is agent-driven acceptance, not an independent human usability trial.

## Automated evidence

- Full Python regression: **266 passed**. The suite used authorized loopback access for its local transport fixtures.
- Node UI checks: **17 passed** across compute, source import and source-specific progress.
- Static validation fixtures cover no-import markers in actions/helpers; missing, ambiguous and incompatible handlers; valid Python signatures; nested helper syntax and TOML/YAML diagnostics; and malformed optional scenarios. HTTP and fresh official stdio validation return the same stage report without touching import markers.
- Execution fixtures use the real trusted subprocess worker behind a fake provider adapter. They cover normal numerical output, incorrect formulas, missing dependencies, decorated registered handlers that become noncallable, invalid output contracts, execution without assertions and navigation without Python execution. Deployment/progress reject new receipts without the required execution and behavioural evidence.
- A disposable Git checkout exercises external edits and sync, a broken helper preventing publication, repair, a Design edit preserving exact Python source, and export/apply/commit of the resulting patch. Application import markers remain untouched.
- Ruff lint/format, JavaScript syntax, diff checks, source distribution and wheel verification passed. Packaged modules and changed panel assets match source.

## Actual browser evidence

A disposable local workspace was served on loopback using the compute test suite's provider fixture. Its adapter starts real trusted subprocesses. The operator allowances, source publication, build review, execution confirmation, persisted operation history and UI use the normal application paths. No live Modal request or tenant data was used.

1. Created a dilution starter through the webapp. **Check project structure** showed structure passed, execution/behaviour not run, and behavioural-test suggestions.
2. Changed the declared handler to require an additional argument, saved, and checked again. The report showed `actions.py:6:1`, structure failed, and execution/behaviour not run. Restoring the handler and saving returned a passing structural report.
3. Published source and built through the fixture provider. Ran the five-event sample: **three Python action events passed and 14/14 behavioural assertions passed**. This includes impossible-dilution recovery and corrected numerical results.
4. Submitted an intentionally wrong expected stock volume. The operation failed with **execution passed / behaviour failed** and the actual versus expected result.
5. Removed all expected-result fields and ran **Run execution checks**. The confirmation explained that no behavioural assertions would run. Execution passed; behaviour remained not run with zero assertions and no new qualifying behavioural pass.
6. Restored the revision's sample and ran again. The final persisted result showed **Structure passed; Execution checks passed · 3 Python action events; Behavioural assertions passed · 14/14 assertions checked**. Reloading preserved the result and the current-source passing status. The completed-operation notice also reported succeeded.

Screenshot evidence was saved locally outside Git; it contains only the disposable project and synthetic fixture results.

## Limits and follow-up

The fixture provider does not establish live Modal isolation, real Benchling compatibility or private Cloud acceptance. Existing Canvas pins were not changed and no deployment was activated. Historical receipts are not retroactively assigned coverage. A compatible runtime build is required after upgrading the changed SDK/worker. Restart running panel/MCP processes to load the new installed code.

Behavioural suggestions identify missing cases and assertion gaps; they do not supply a scientific oracle or prove branch coverage. Review expected values independently and retain the agreed cases in source. See [project checks](../project-checks.md).
