# Browser and LLM/MCP authoring walkthrough — 2026-11-07

Result: **all five authoring stages passed** against application commit `4752d67`.

Codex operated the actual webapp through browser controls and called the connected Rebeca MCP tools as the LLM. Project mutations used those two interfaces. No CLI simulation, direct database mutation or substitute MCP test client was used to stand in for a participant action. A shell command was used for operator setup to start the webapp against the MCP server's configured workspace; the remaining shell work inspected Git and recorded this evidence.

This is an agent-performed acceptance check, not an independent human usability trial or verification of another external assistant/client. Per-stage participant timings were not measured.

## Preparation and scope

- Read `rebeca://reference`, discovered capabilities and listed the connected workspace's existing projects.
- Started the browser panel against that same local workspace and confirmed it showed the same catalog. The test browser used `http://127.0.0.1:8879`.
- Created a dedicated seed, `walkthrough-roundtrip-20261107`, through MCP from the reference's working dilution starter. The browser then opened this existing project in Design.
- Used dedicated synthetic trial projects. Existing projects retained their original versions. No existing source, connection or deployment was changed.
- No publication, build, execution or deployment request was made. The status strip correctly continued to show no snapshot, build or passing test for these drafts.

## Observed stages

| Stage | Actual interaction and readback | Result |
| --- | --- | --- |
| Open the webapp | Opened the seed in Design; inspected its input screen, calculation, condition, result/correction paths and draft status. | Passed |
| Edit through the GUI | In the input screen, changed the button label from `Calculate volumes` to `Calculate dilution`, applied properties and saved version **2**. MCP `read_project` and `read_design` returned that exact label, stable button ID/destination and unchanged Python. | Passed |
| Edit the same project through the LLM | After reading version 2 through MCP, changed the reminder threshold/text from 1 µL to 2 µL and extended the scenario to seven events with a 1.5/98.5 µL case and expected reminder. `update_project` saved version **3** using expected version 2. Static validation returned valid with no diagnostics, and MCP preview reported no execution. The browser's **Reload saved version** loaded draft v3; Code showed the new threshold/reminder and the preserved GUI label in YAML. | Passed |
| Create through the GUI | Created `walkthrough-gui-20261107` from the browser's dilution starter. In Design, changed the introduction to begin `Prepare buffer samples.`, applied properties and saved version **2**. MCP listed the new project and read that exact text with unchanged Python; static validation passed. Leaving and reopening the project in the browser retained the text. | Passed |
| Create through the LLM | MCP `create_project` created `walkthrough-ai-20261107` at version **1**, with an introduction beginning `Prepare assay samples.`. Static validation and preview succeeded. Returning to Projects refreshed the browser catalog; the GUI opened the project and showed that wording. In Design, changed its button label to `Calculate assay dilution` and saved version **2**. MCP read back that label and confirmed that the LLM introduction and Python were preserved. Static validation passed again. | Passed |

Final MCP readbacks confirmed versions **3 / 2 / 2** for the seed, GUI-created and LLM-created projects respectively. Creating/editing the latter two did not change the seed or each other.

## Findings

- The browser and LLM can share saved source without export/import or copying files between projects.
- The assistant must use the webapp's actual workspace. This check used the connected MCP server's configured workspace, rather than a separate disposable panel directory.
- The browser requires an explicit refresh point: **Reload saved version** after an MCP edit, and returning through **Projects** after MCP creates a project. Both worked in this walkthrough.
- GUI edits used Design properties and the header Save action, not the Code editor or a terminal.
- No application defect blocked the five-stage sequence.

## Evidence and remaining gates

The browser screenshot of the MCP-created project at v2 shows its saved assay introduction and the GUI's `Calculate assay dilution` label. A local review copy is retained under `.rebeca/acceptance/browser-mcp-20261107/ai-gui-roundtrip.png`, outside Git. The three trial drafts remain available for inspection.

The new numerical assertions were authored but **not executed** during this check. No new calculation correctness, isolated execution, live Benchling compatibility, private Cloud integration or third-party desktop-client compatibility claim follows. Those checks and an independent participant walkthrough remain separate acceptance gates.
