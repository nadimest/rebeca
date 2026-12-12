# Check a Rebeca project after an edit

Use the same checks after a GUI, MCP or external Git edit. The source remains `rebeca.yaml`, Python actions/helpers and `pyproject.toml`; validation does not translate arbitrary Python into a visual language.

## Start in the webapp

1. Save the draft and open **Build & test → Check project structure**. Read any file/line diagnostics. This check does not import or execute project code.
2. Review **Suggested behavioural tests**, including the preparation status of `ci-events.json`. Add or repair sample events and expected results in the source. Suggestions do not invent scientific answers or claim measured coverage.
3. Publish the reviewed source, build its environment and run the sample scenario. Review the compute confirmation before admission. Inspect the separate Structure, Execution checks and Behavioural assertions results in the run details.

The assistant's existing `validate_project` tool returns the same static diagnostics, stage descriptions and `test_plan` suggestions. It retains no execution/build permission. The shared CLI/Git publication and CI paths also use the project contract; `rebeca check` now checks helper Python syntax and dependency metadata as well as the declaration. Restart the panel and MCP server after upgrading their installed code.

## What each layer establishes

| Layer | Checks | Does not establish |
| --- | --- | --- |
| Structure | Supported declaration fields and references; Python syntax in every project `.py` file; unique top-level declared handlers callable with one positional Context and no extra required arguments; dependency metadata shape | Successful imports, actual decorated bindings, dependency availability or a correct calculation |
| Execution | In the explicitly admitted worker: module import, actual callability/signatures of all registered handlers, selected action execution and existing JSON/state/output/screen contracts | Correct results for untested inputs or actions not exercised by the scenario |
| Behaviour | Explicit expected screens, text updates and state values compared with actual scenario results | Scientific correctness beyond the chosen cases, real Benchling compatibility or general path coverage |

Static inspection never evaluates decorators or default values. Their effects are checked when importing the application inside the execution boundary. Valid Python remains Python; a syntax/contract check is not a security sandbox. Production execution continues through the existing isolated provider adapter, with the existing resource/network/credential restrictions.

Drafts can remain invalid while being repaired. Structure must pass before source publication. A malformed optional fixture file is reported separately as a test-preparation problem; it does not turn application code into invalid syntax. It is never silently replaced with a generated scenario. If `ci-events.json` is absent, the existing generated starting event remains available for author review.

## Execution-only checks versus behavioural tests

Events without `expect_page`, `expect_state` or `expect_updates` can be run as **Run execution checks**. The confirmation and result explicitly say that no behavioural assertions are being tested. A successful execution-only operation does not produce a new deployment-qualifying behavioural receipt or a passing behavioural badge.

For new detailed receipts, deployment requires a nonempty successful scenario with all selected behavioural assertions checked and passed. Projects declaring Python actions must also execute an action successfully: navigation-only fixtures do not check imports or runtime bindings. An application containing no Python actions can be tested through navigation alone. Historical receipts without the new stage metadata retain their original interpretation; they are not retroactively claimed to have performed the new checks.

Results show action-event counts, checked versus declared assertion counts, completed action names and actions not completed by the scenario. A failed action blocks behavioural success; an incorrect expected result can fail behaviour while execution still passes. Tests stop at the first failed event, so later assertions are not counted as checked. Runtime contract changes alter the pinned runtime fingerprint; build a release for the new runtime rather than reusing an incompatible environment. Existing Canvas pins are not migrated by validation or testing.

## Choosing behavioural cases

For the dilution starter, review these cases with the person responsible for the calculation:

| Case | Independently chosen check |
| --- | --- |
| Ordinary calculation | 10 mM stock, 2 mM target, 100 µL final volume gives 20/80 µL |
| Impossible dilution | A 20 mM target from 10 mM stock shows the error path and clears old results |
| Correction | Correcting the target to 1 mM produces 10/90 µL rather than retaining the error or old result |
| Threshold | Values below, equal to and above the chosen reminder threshold produce the agreed reminder behaviour |
| Equal concentrations | Target equals stock; no diluent is required |
| Invalid input | Empty, nonnumeric, nonfinite and nonpositive values have the agreed rejection behaviour |
| Repeat use | Changing inputs after a successful calculation produces the new recipe |

Use a trusted independent calculation or specification for expected values. Deriving expected values from the implementation under test can reproduce the same mistake. Make concentration/volume units and display rounding explicit. Current JSON assertions compare exact values; there is no expression language or approximate-comparison operator. Use suitable exact reference cases or assert the agreed rounded text where appropriate.

Generic suggestions identify missing assertions, buttons not referenced by the saved fixtures, invalid/boundary inputs, branch outcomes, correction and regression examples. A button appearing in a fixture file does not prove that execution reached it or that all branches were covered. Advanced JSON edits apply to the submitted run; save a corrected `ci-events.json` and publish a new source snapshot to retain a regression scenario.

## External source round trip

Edit/commit a normal linked checkout, review/sync its exact commit, and run the shared checks. An invalid external edit stays available as a repairable draft and cannot be published as valid source. After repair, Design edits must preserve Python/helper source when exporting a source map or Git patch. The regression suite exercises that import → invalid diagnostic → repair → Design edit → Git patch round trip without importing the project.

Actual numerical execution, provider isolation and live Benchling acceptance remain distinct evidence. A local provider fixture can exercise the real worker protocol and assertions without establishing live provider or tenant compatibility.
