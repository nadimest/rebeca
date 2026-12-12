# Webapp walkthrough observation sheet

Use with [the participant walkthrough](first-tool.md). This is a blank template, not evidence that a trial has happened.

- Trial date and application commit/version:
- Workspace type: local / private Cloud / other:
- External assistant and client actually used:
- Scope agreed before starting: authoring / authoring and execution / separate live Canvas:
- Participant's relevant prior experience, without identifying personal details:
- Setup completed before timing: webapp URL, starter project and same-workspace assistant connection:

| Stage | Required evidence | Outcome: pending / independent / assisted / blocked | Elapsed time and interventions |
| --- | --- | --- | --- |
| Open and understand the webapp | Participant finds the prepared project, inputs, result/correction paths and status | Pending | |
| Edit through the GUI | Label saved, retained after reopening and reflected in source | Pending | |
| Edit the same project with the LLM | LLM first reads the GUI change; browser reads the LLM change; GUI change preserved | Pending | |
| Create through the GUI | Separate project created and edited in GUI; LLM reads its saved change | Pending | |
| Create through the LLM | Separate project created by LLM; GUI opens and edits it; LLM reads that edit | Pending | |

Record numerical execution separately for each tested revision. Reading expected outputs or seeing a static preview does not count.

| Execution checkpoint | Actual evidence | Outcome |
| --- | --- | --- |
| Baseline starter | Reviewed browser test receipt; 20/80 µL, impossible-dilution error with old results cleared, then 10/90 µL | Not tested |
| GUI-edited source | Receipt for that source; label edit preserved and numerical assertions pass | Not tested |
| LLM-edited source | Receipt for that source; 1.5/98.5 µL case and the 2 µL reminder verified | Not tested |
| Real Benchling Canvas | Separately selected development installation and actual calculation/correction interactions | Not tested |

## Findings

- First point of confusion:
- Any terminal command or JSON editing needed during participant tasks, and why:
- Workspace mismatches or stale versions, and how they were resolved:
- Changes the participant completed without help:
- Tasks that failed or were skipped:
- Product changes needed before repeating the trial:

Do not commit credentials, tenant data, private source or raw webhook payloads. Use sanitized summaries and approved evidence references. Automated tests and maintainer-driven checks are supporting evidence, not an independent participant result.
