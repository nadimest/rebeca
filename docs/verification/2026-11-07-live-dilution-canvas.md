# Live dilution starter in a real Benchling Canvas

Date: 2026-11-07. The user supplied an authenticated browser on an existing development-tenant notebook entry dedicated to synthetic launcher proofs. This is agent-driven live acceptance of the dilution starter, extending the [browser/MCP/Git and Modal verification](2026-11-07-restart-source-roundtrip.md).

## Preparation and exact release

The existing development app, installed Canvas feature, saved connection credentials and operator target were reused. The receiver/worker were stopped initially. The agent started the existing ngrok development tunnel with request inspection disabled and the supervised Rebeca service against the same local workspace. Only the signed webhook receiver was exposed; the operator panel remained on loopback. Existing compute/access/interaction ceilings were retained.

Through Benchling's Developer Console, the agent changed only the development app's webhook URL to the receiver's generated connection URL, retained Stable routing, and reopened the dialog to verify the saved value. The former route was saved privately for recovery. Connection verification succeeded for authentication, installation visibility and HTTPS reachability. No app installation, manifest update, secret rotation or scientific-object permission change was made.

Through the Rebeca webapp, the agent reviewed the existing successful seven-event / 20-assertion receipt and activated that tested release on the configured development target. A fresh **REBeCA workflows** Canvas was inserted into the synthetic notebook entry, created using Benchling's Create control, and selected the dilution project from the signed live catalog.

| Identity | Value |
| --- | --- |
| Source revision | `f172a8ab4a282de4fd8bddfb9d24ab4e9172bec352957eacfde5862df5b07777` |
| Runtime fingerprint | `ebb68010b84e2fa17dcd8672a705dc4ba7cfa3c7e4254ea4d1abe4651654ece4` |
| Built release | `afebaaaf30065e3f837055500e23003e8c72519369bc899c15bf04638521268b` |

The Canvas pin matched this exact release. It displayed the earlier GUI-authored introduction, then executed the MCP-edited Python with the 2 µL reminder threshold. No new environment build or isolated fixture test was required for this live run.

## Browser interactions and observed results

All calculations below were entered and submitted in the real Benchling notebook Canvas. The existing signed ingress → durable dispatch → real Modal action worker → Canvas GET/PATCH path handled the interactions.

| Case | Inputs: stock / target / final volume | Observed result |
| --- | --- | --- |
| Ordinary dilution | 10 mM / 2 mM / 100 µL | 20 µL stock + 80 µL diluent |
| Impossible dilution after a valid result | 10 mM / 20 mM / 100 µL | Correctable error: dilution cannot increase concentration; prior recipe absent |
| Correction | 10 mM / 1 mM / 100 µL | 10 µL stock + 90 µL diluent; error replaced by valid recipe |
| Changed reminder threshold | 10 mM / 0.15 mM / 100 µL | 1.5 µL stock + 98.5 µL diluent, with the below-2-µL reminder |

The final result and reminder survived a full notebook reload. Reload did not admit another action or change the release pin.

Rebeca's Sessions UI showed one new Canvas session with **nine completed activities**: creation, project selection, four successful Python action runs and three successful navigation steps. All **16 Canvas deliveries** (seven pending views and nine final views) completed on their first attempt. No activity required attention. The persisted receipts independently agreed with the four numerical/error states; the invalid case recorded `valid=false`, cleared stock/diluent values and an empty result. Action-worker elapsed times were approximately 1.55–1.95 seconds; these are not end-to-end webhook latency measurements.

Seven project interaction allowances were consumed, leaving seven on the existing development target. Opening/selecting the catalog and reloading allocated no Python action sandbox. No scientific records, instruments or external scientific broker were used.

## Evidence, running state and limits

Screenshots of the ordinary, invalid, corrected and threshold results, the private Canvas/target pin and a sanitized receipt summary are retained under the ignored `.rebeca/acceptance/live-dilution-20261107` directory. Tenant identifiers, credentials, notebook URLs and raw webhook bodies are excluded from this committed record. Request-body inspection was disabled on the temporary tunnel.

The tested deployment, supervised runtime and temporary development tunnel were left running for the user's inspection. The previous webhook route is retained privately. This setup depends on those local processes and tunnel remaining available; it is not permanent or managed hosting. Earlier Canvas pins and other project sources were not modified.

This closes the live development-tenant Canvas demonstration for this exact starter/source/runtime. Independent customer installation, private Cloud compatibility, a human first-use trial and broader Benchling component/scientific integrations remain separate acceptance gates.

Official documentation checked for the existing UI/lifecycle: [Canvas creation, subscriptions and interactions](https://docs.benchling.com/docs/introduction-to-app-canvas), [text inputs, buttons, selectors and Markdown blocks](https://docs.benchling.com/docs/app-canvas-block-reference), and [Stable/Suffixed routing](https://docs.benchling.com/docs/changelog/2026/6/16). No new Benchling API or component support was added during this acceptance run.
