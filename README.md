# REBeCA

**Build scientific workflows that run inside Benchling, with Python logic and a runtime you control.**

Rebeca makes custom apps for Benchling simpler to build and change. Design screens and workflows visually, add application logic with Python, and edit the same project with your own AI assistant.

It's for scientists and scientific software developers who know some Python and want to share a useful tool with their lab. Rebeca uses Benchling App Canvas blocks; it inherits their interface limits.

## Need a lab-specific implementation?

I build custom lab software and Benchling integrations, with source code and a documented handover so your team can own, change, and operate the result. Rebeca is one tool I use when it fits the workflow.

Tell me what a scientist needs to do, which systems are involved, and who will run the software. I'll help scope an implementation, its deployment, and its maintenance responsibilities. Contact [Nadim Morhell](mailto:nadimest@gmail.com), or read [implementation help](docs/implementation-help.md).

## Start with a dilution calculator

The included calculator takes stock concentration, target concentration, and final volume. For **10 mM stock → 2 mM target in 100 µL**, it returns **20 µL stock + 80 µL diluent**.

It also handles impossible dilutions, lets you correct your inputs, and warns about small transfer volumes. Use it as a starting point, then change a rule or build your own workflow.

## Open your workspace

You'll need Python 3.12+ and `uv` installed. Clone the repository, then run:

```sh
git clone https://github.com/nadimest/rebeca.git
cd rebeca
uv sync --locked --all-extras
uv run rebeca panel --state-dir .rebeca/workspace --port 8769
```

Open [http://127.0.0.1:8769](http://127.0.0.1:8769), then:

1. Choose **New project → Dilution calculator · working example**.
2. Name your project and choose **Create project**.
3. In **Design**, open a screen with **Edit screen**. Change its text or button label, apply the properties, and save.
4. Open **Code** to see the screen definition in `rebeca.yaml` and the calculation in `actions.py`.
5. Open **Build & test → Check project structure** to check your source for errors.

You can create and edit projects without Benchling credentials, a Modal account, or an AI subscription. The workspace saves projects on your computer in the state directory you chose; use that same directory when you restart it.

**Design and Code previews are static.** They show your screens without running Python. To calculate results, use the separate [local example runner](examples/dilution-calculator/README.md), or configure [Build & test](docs/build-test.md) for isolated execution through Modal.

Keep the workspace on your own computer. The local panel has operator access and must stay on localhost.

## Work with your AI assistant

Open **AI clients** in the workspace and copy its MCP connection settings into a compatible local assistant. MCP is the connection that lets the assistant read and edit the projects you see in your browser.

After connecting, give it your project ID and ask:

> Read Rebeca's reference and capabilities, then read project `<project-id>`. Change the low-volume reminder from 1 µL to 2 µL. Preserve the calculation, units, and my screen edits. Add a test for a 1.5 µL stock transfer, save using the current draft version, and validate the source. Don't publish, build, run, or deploy it.

In the browser, choose **Project actions → Reload saved version** to see its changes. Save your browser edits before switching to the assistant.

The local MCP connection supports authoring and source snapshots. Build, test, and deployment happen separately in the workspace. See [assistant setup](docs/authoring-transports.md) or the [guided browser and assistant walkthrough](docs/first-tool.md).

## Put your tool in Benchling

When you're ready to share a running tool, you'll need a Benchling app installation you can configure, a Modal account for isolated Python execution, and a host for Rebeca's webhook receiver and workers.

1. Set up your installation and credentials through **Connections**, following [connection setup](docs/connections-onboarding.md).
2. In **Build & test**, choose **Publish source** to save a source snapshot, build its environment, and run the sample scenario. Review the results before deploying.
3. In **Deploy**, activate the tested release on your configured target, then open it in Benchling Canvas.

Saving a draft or creating a source snapshot doesn't deploy it. Existing Canvases keep the release they started with, so deploying an update doesn't silently change their calculations.

See [build and test](docs/build-test.md) and [deployment instructions](docs/deployments.md) for setup, compute limits, and rollback.

## What fits today?

Rebeca supports small calculations and guided workflows with explicit Python actions. You can build forms and result screens, branch on results, reuse computation, and keep application state between interactions.

Each project contains its screen and workflow definition, Python code, and dependencies. You can export that source, edit it outside Rebeca, and use the existing Git import and patch workflow.

The isolated runner uses Python 3.12, supported public binary-wheel dependencies, and network-blocked actions. External scientific access uses separately configured connections. Notebook import, arbitrary network access from actions, and self-service managed hosting aren't available.

Check [workload fit](docs/workload-fit.md) before adapting a larger analysis.

## Preview status

This is a developer preview. The dilution example has passed real Modal execution with **20/20 assertions** and has run in a real development-tenant Benchling Canvas, including invalid-input recovery and reload. GUI and connected-assistant edits have also been checked against the same saved projects.

Independent first-use testing and installation in a separate customer's Benchling environment are still pending. The self-hosted runtime works independently of Rebeca Cloud. This preview does not include a managed hosting service.

The [verification records](docs/verification/) describe what was tested. The [launch plan](docs/launch-plan.md) tracks the remaining work.

## Guides and feedback

| You want to… | Start here |
| --- | --- |
| Follow a guided first project | [Browser and assistant walkthrough](docs/first-tool.md) |
| Run the calculator locally | [Dilution example](examples/dilution-calculator/README.md) |
| Write your own application | [Authoring guide](docs/authoring-guide.md) and [workflows and screens](docs/application-flows.md) |
| Show a live plot or image stream | [Streaming recipe and self-hosted example](docs/live-streaming.md) |
| Keep your source in Git | [Git projects](docs/git-projects.md) |
| Inspect runs and errors | [Workspace and Sessions guide](docs/control-panel.md) |
| Work on Rebeca itself | [Development guide](docs/development.md) |

For feedback or workflow implementation help, contact Nadim Morhell at [nadimest@gmail.com](mailto:nadimest@gmail.com). If you hit a problem, include what you tried, the error, and your Rebeca version. Keep credentials and private lab data out of reports.

## License

Rebeca is open source under the [MIT License](LICENSE). You can use, modify, self-host, and build commercial offerings with it under those terms.

Bundled third-party code retains its [own license notice](src/rebeca/panel_assets/syntax.LICENSE.txt). See [NOTICE](NOTICE) for attribution.
