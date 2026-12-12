# MIT public developer preview: December 12, 2026

The owner authorized publishing the current self-hosted tool under MIT, with an invitation for specific lab and Benchling implementations. No runtime, editor, or example features were added for release.

## Checks

- 266 Python regression tests passed with loopback networking enabled on the source snapshot. The release worktree's implementation and test files match that tested snapshot.
- 17 panel JavaScript checks passed. Ruff lint and formatting checks passed.
- A fresh `uv sync --locked --all-extras` installation succeeded. Its CLI statically validated the dilution starter and ran the trusted local example: 20/80 microliters, impossible-dilution rejection, then 10/90 microliters.
- Source and wheel packages built with `License-Expression: MIT`. The wheel includes the exact MIT LICENSE, NOTICE, Prism notice, browser assets, and packaged dilution starter. Primary README, implementation-help, and current-decision documentation links resolve locally.
- Publication uses a clean source snapshot. Credentials, local runtime state, generated marketing images, and private Git history are excluded. The public Fly configuration uses example placeholders.

## Limits

The regression and local example checks do not establish new live Benchling or Modal compatibility. Earlier development-tenant evidence retains its stated scope. Independent human first use and an independent customer installation remain unverified. This preview includes no managed hosting service.
