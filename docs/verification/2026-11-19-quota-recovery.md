# Live Canvas allowance and recovery — 2026-11-19

The existing development Benchling installation, signed webhook tunnel, synthetic notebook and tested walkthrough release were reused. The self-hosted supervisor was restarted with the quota-screen change. No new app installation, permissions, deployment release or scientific data write was introduced.

## Observed live journey

- The organization owner changed the actual connection limit through the linked Cloud Connections page. Temporarily setting the cumulative ceiling to the existing 48 reservations left zero remaining.
- A freshly inserted real Canvas displayed the project picker with **0 of 48 interactions remaining**, identified as shared across projects on the connection. Creating the Canvas and selecting a project did not reserve an interaction.
- Pressing the walkthrough navigation button delivered the illustrated **Limit reached** screen and enabled **Check limit again** control. It survived notebook reload. Its durable dispatch job completed and delivered without an execution ID or an additional reservation. Checking while empty also consumed no slot.
- Restoring the previous total limit of 96 through Cloud, then checking again, restored the original walkthrough page. It did not replay the blocked action.
- A second test edited the synthetic plate selection and threshold to a nondefault plate and **1.60**, then temporarily exhausted the ceiling at 49 reservations. Submitting the form returned the limit screen without executing its Python action. The runtime binding retained both edited values and its input page.
- Refilling to 96 and checking again restored those exact form values in Benchling. Explicitly submitting the restored form completed a real provider execution and rendered the correct plate map: **0 of 96 wells above 1.60**. The connection ended at **50 used, 46 remaining**.
- Cloud Sessions displayed the same newly created Canvas, its delivered limit notices, navigation and completed action. Cloud project progress/review showed the existing published, built, tested and active release, including earlier Canvas pins. Publishing the existing Cloud source synchronized its exact immutable identity to the linked runtime.

The illustrated system screen uses an embedded SVG inside the existing supported Markdown block plus native Markdown and a Button. The illustration was reduced to fit the narrow Benchling pane. No hypothetical component, browser script, installation API or external image service was added for quota recovery.

## Regression evidence and scope

All **266** shared-core tests pass, including atomic concurrent quota admission, event replay, no-execution denial, refill recovery, input retention, ordered delivery and existing authorization fixtures. **40** private Cloud tests pass against disposable local Postgres, including organization isolation, current membership, owner-only operations, source-sync conflicts and CSRF/Origin boundaries. Ruff checks/formatting, JavaScript syntax checks and diff whitespace checks pass.

This acceptance covers the existing development installation and local single-host pilot. It does not establish managed Cloud availability, new installation onboarding or a billing system. The existing webhook/media tunnels and runtime services were left running for manual inspection; local process and tunnel availability remain necessary. Screenshots and all private tenant configuration remain outside Git.
