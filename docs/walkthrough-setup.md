# Prepare the webapp walkthrough

This is maintainer setup for [the participant walkthrough](first-tool.md). Prepare it before the participant starts; their five-stage walkthrough uses the browser and an external LLM, without terminal commands or source-file transfers.

## Prepare one shared workspace

Use a disposable local workspace for the trial. Install dependencies and start the webapp:

```sh
uv sync --locked --all-extras
uv run rebeca panel --state-dir .rebeca/walkthrough --port 8769
```

Open `http://127.0.0.1:8769`. Through **New project**, create **Walkthrough dilution** from **Dilution calculator · working example**, with project ID `walkthrough-dilution`. Use a fresh workspace, or choose unique IDs rather than replacing earlier trial projects. Leave this starter unchanged for the participant.

In **AI clients**, copy the displayed MCP configuration into the participant's chosen external assistant. That configuration must point to this same workspace. Verify that the assistant can read Rebeca's reference and capabilities and list `walkthrough-dilution`. Prepare the connection before starting the usability clock. An assistant that only edits the checkout is not connected to this webapp's drafts.

Give the participant the workspace URL, starter name/ID and connected assistant. Keep the local process running throughout the trial. See [control-panel operation](control-panel.md) and [MCP setup](authoring-transports.md) for operator details. A hosted workspace requires its own supported authentication/assistant transport; do not assume local stdio reaches Cloud.

## Prepare the execution scope explicitly

For the browser authoring and GUI/LLM round-trip tasks, no Benchling connection or application execution is required.

To include actual calculation results in the webapp walkthrough, configure Modal and explicit build/event allowances using [Build & test setup](build-test.md). Before the trial, publish/build/test the unchanged starter once through the webapp, verify its sample results, and budget for the participant's reviewed builds/tests after source edits. New source revisions require their own build/test; a prebuilt starter does not cover later edits. Do not silently run compute from the assistant or waive confirmation to make the walkthrough appear smoother.

Record the chosen scope before starting:

- **Authoring:** the five browser/LLM stages, with numerical execution marked not tested.
- **Authoring and execution:** those stages plus successful browser build/test results for the selected source revisions.
- **Live Canvas:** a separately selected development installation, with its own connection, deployment and live interaction acceptance. A local preview or isolated fixture run does not satisfy this scope.

The current workspace preview is static. It cannot provide an interactive type-and-calculate experience inside Design or Code preview. If that experience is required, record it as a product gap; do not substitute a terminal simulator and mark the webapp task complete.

## Observe rather than complete the tasks for the participant

Use [the observation sheet](walkthrough-observation.md). Note each instruction or repair you supply, including assistant configuration changes and stale-version recovery. Do not turn maintainer automation into evidence of independent usability. Record which assistant/client was actually used; protocol tests do not establish compatibility with every external LLM client.

Use synthetic inputs and trial project names. Keep credentials, tenant identifiers, private source and raw webhook payloads out of committed observation records. Publication rights, a public license grant and managed launch remain separate decisions.

Optional developer checks such as CLI simulation and the Python/Node regression suites belong to development verification. They are not participant steps or substitutes for browser and LLM acceptance.
