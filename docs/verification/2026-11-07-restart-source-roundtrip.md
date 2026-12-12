# Restart, browser/MCP source round trip and real Modal execution

Date: 2026-11-07. Agent-driven acceptance on synthetic disposable projects in the existing local test workspace. This extends the [project-checks fixture verification](2026-11-07-project-checks.md).

## Restart and connection scope

The existing panel was stopped after confirming there were no active/interrupted compute operations, then restarted from the updated checkout on its existing loopback port, 8879, against the same workspace. The new browser check report was verified after restart. Four pre-existing uncommitted UI/documentation changes were retained and excluded from the verification commit.

The old stdio MCP processes were also stopped. Codex's attached Rebeca connector then returned **Transport closed**, rather than reconnecting automatically. No MCP restart tool was exposed, and computer use could not access Codex Settings. The user was asked to select Restart in Settings → MCP servers. Reconnection was initially unverified; the follow-up below closes that gate.

To continue useful acceptance work, the agent launched fresh Rebeca stdio servers through the official MCP Python client, using the same configured Python executable, server command and workspace. Every connection initialized MCP, read `rebeca://reference`, confirmed the new `project_checks` metadata, discovered the requested tool and invoked it through `ClientSession.call_tool`. These were real MCP protocol operations against the running browser's workspace, not direct calls to authoring service methods. Those operations established the updated server's browser/MCP round trip while recovery of the attached connection remained pending.

## GUI-created project and changed calculation

Created `restart-roundtrip-20261107` through **New project → Dilution calculator**. Edited the introduction through Design and saved v2. Changed the Python handler to require another argument and saved v3. The browser reported `actions.py:6:1`, structure failed, execution/behaviour not run, and publication disabled.

The fresh MCP client read v3 and confirmed both the GUI introduction and broken handler. Its validation returned the same handler diagnostic. Through MCP, the agent repaired the handler, changed the low-volume reminder from 1 to 2 µL, and added a 1.5 µL stock-transfer regression case. Saved v4 retained the GUI edit and contained seven events with 20 explicit assertions. The expected 1.5/98.5 µL volumes were independently selected from the dilution relationship; the expected rounded text also checks the new reminder.

Reloading the browser showed v4. Structure passed; suggestions correctly described static preparation rather than executed evidence. The agent published the repaired source through the browser, reviewed the existing development compute policy, and admitted one real Modal build followed by the seven-event scenario. No fixture provider or trusted-local execution fallback was used for this build/test.

| Identity | Value |
| --- | --- |
| Source revision | `f172a8ab4a282de4fd8bddfb9d24ab4e9172bec352957eacfde5862df5b07777` |
| Runtime fingerprint | `ebb68010b84e2fa17dcd8672a705dc4ba7cfa3c7e4254ea4d1abe4651654ece4` |
| Built release | `afebaaaf30065e3f837055500e23003e8c72519369bc899c15bf04638521268b` |

**Result: build succeeded; seven events succeeded; four Python action events passed; all 20/20 behavioural assertions passed.** Coverage reported `calculate` completed and no unexecuted action names. Cases covered 20/80 µL, impossible-dilution rejection with old results cleared, correction to 10/90 µL, and 1.5/98.5 µL with the new reminder. The browser showed current source published, built and passed, with deployment inactive. Persisted operation metadata agreed. Exactly one build and seven fixture-event allowances were reserved.

## MCP-created project and external Git return

Created `restart-ai-20261107` through MCP, then exported its source through MCP into a disposable local checkout. Operator setup linked its committed baseline to the project; no remote repository or credentials were configured.

1. An external Git commit added a syntactically broken `helpers.py`. MCP reviewed and synchronized the exact commit into draft v3. The browser reported `helpers.py:3:24`, structure failed, and publication disabled.
2. The helper was repaired and committed externally. MCP reviewed/synchronized that exact commit; browser reload returned an editable valid v4.
3. Through Design, changed the calculation button label to **Calculate checked dilution**, saved v5, and checked structure successfully.
4. MCP export read the GUI label. Byte-for-byte comparison confirmed both `actions.py` and `helpers.py` survived the Design edit unchanged.
5. Exported the Git patch through MCP, checked/applied it to the linked checkout, compared every exported source file, and committed the result on `codex/restart-source-roundtrip`. The disposable checkout was clean. MCP then reviewed/synchronized the returned commit to v6 without conflicts.

The second project was not published or executed. The primary project's execution receipt does not cover the second project's distinct source. All five pre-existing project versions were unchanged. Both disposable drafts remain available for inspection. Screenshot and protocol evidence are retained locally under the ignored `.rebeca/acceptance/restart-20261107` directory and temporary paths, outside Git.

## Attached connector recovery follow-up

On the user's subsequent continuation, the attached Codex Rebeca tools worked directly. Reading `rebeca://reference` returned the new `project_checks` metadata. Direct `read_project` and `validate_project` calls succeeded for both trial projects: the GUI-created project remained v4, and the MCP/Git project remained v6. Both passed structure with no diagnostics and reported seven prepared events / 20 assertions. Direct readback retained the 2 µL threshold and the second project's GUI-authored label. Static reports continued to say execution/behaviour not run, independently of the earlier persisted execution receipt.

The panel was no longer listening on port 8879 at this follow-up. It was restarted as a detached process against the same workspace. Browser acceptance then confirmed the persisted current-source pass: four Python action events and all 20/20 assertions. No additional build or test was admitted. The browser was left open on that result. This closes the attached MCP restart/readback gate.

## Remaining acceptance

Real Benchling Canvas, private Cloud compatibility and independent human usability remain separate gates. No Benchling deployment was activated, no existing Canvas pin changed, and no remote Git push was performed.
