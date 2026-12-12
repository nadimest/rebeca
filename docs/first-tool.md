# Your first Rebeca tool: a webapp walkthrough

Use the Rebeca webapp and your connected AI assistant to work on the same project. The walkthrough starts with a prepared workspace URL and a dilution project already available. You should not need a terminal, a source checkout or a handwritten JSON mapping.

The maintainer prepares the workspace and assistant connection using [walkthrough setup](walkthrough-setup.md). If either is missing, record a setup blocker before starting. Rebeca uses your external assistant through MCP; there is no built-in chat panel.

## 1. Open the webapp and explore an existing project

Open the supplied workspace URL in your browser. In **Projects**, open **Walkthrough dilution**; the maintainer should supply its exact project ID too.

In **Design**, identify the input screen, Python calculation, condition, result screen and correction screen. Choose **Edit screen** on the input screen to inspect its text, fields and calculation button. Return to the workflow through the breadcrumb. Open **Code** to find the same screen definition in `rebeca.yaml` and the calculation in `actions.py`.

Read the status strip. Explain what is saved and whether this source has a published snapshot, a build, a passing test and an active deployment. Open **Build & test → Check project structure** to inspect the three check layers and **Suggested behavioural tests**. Structure checking does not run Python; [project checks](project-checks.md) explains the execution and assertion results.

**Check:** you can find the inputs and both result paths, and distinguish the saved draft from a tested or deployed release.

**Preview is static.** Design and Code preview do not execute the calculation. For the execution part of this walkthrough, the maintainer must prepare **Build & test** with compute configured. Review the supplied sample scenario, then choose **Run sample scenario** and confirm the displayed compute request. Inspect the results in the webapp: 20 µL stock + 80 µL diluent, an impossible-dilution error with old results cleared, then 10 µL stock + 90 µL diluent after correction. Publish/build the prepared source through that view first if needed.

If compute is unavailable, record this as an authoring-only walkthrough. Viewing a preview or reading expected values is not a successful calculation test. An interactive calculation inside a real Benchling Canvas is a separate acceptance step.

## 2. Change the existing project through the GUI

In **Design**, choose **Edit screen** on the input screen. Select the **Calculate volumes** button and change its **Label** to **Calculate dilution**. Choose **Apply properties**, then **Save changes** in the project header.

Leave and reopen the project. Confirm that the label persists. In **Code**, inspect `rebeca.yaml`: the label should have changed while the button ID and destination remain the same. Use **Project actions → Validate source** to check the saved structure.

**Check:** the GUI edit is saved in the project's source and survives reopening. No terminal or manual source edit was needed. If the prepared walkthrough includes execution, publish/build/test the changed source through the webapp and review its numerical results; the earlier release does not test this new draft.

## 3. Change that same project with your LLM

Save all GUI changes before switching to your assistant. In **AI clients**, use the connection prepared for this workspace. Give the assistant the exact project ID from step 1 and this request:

> Read Rebeca's reference and capabilities, then read project `<project-id>` from the connected workspace. First confirm its current draft version and that its calculation button is labeled “Calculate dilution.” If you cannot see that GUI edit, stop and report the workspace mismatch.
>
> Change the low-stock-volume reminder from 1 µL to 2 µL. Preserve the GUI label change, calculation, units and unrelated source files. Extend the supplied sample scenario to check that 10 mM stock to 0.15 mM target in 100 µL gives 1.5 µL stock and 98.5 µL diluent, with the new reminder. Save using the current expected draft version, validate statically and preview. Report the saved version and changed files. Do not publish, build, execute or deploy, and do not claim that numerical tests have run.

Return to the webapp. Choose **Project actions → Reload saved version**. Inspect the reminder change in **Code**, confirm the button still says **Calculate dilution** in **Design**, and check the new draft version. The existing deployment, if any, should still refer to its earlier release.

If execution is part of the prepared walkthrough, use **Build & test** to publish/build this version and run the updated sample scenario. Review the actual numerical results and reminder in the event details.

**Check:** the LLM read the GUI's saved change, updated the same project and preserved that change. The browser then read back the LLM's saved source. Copying files between separate projects does not satisfy this check.

## 4. Create a new project through the GUI

Return to **Projects** and choose **New project**. Keep **Dilution calculator · working example**, name it **Dilution GUI**, and choose **Create project**.

Open the input screen in **Design**. Change its introductory text to mention preparing buffer samples, apply the properties and save. Leave and reopen the project to confirm the change. Ask the assistant to list projects and read this project's saved introductory text without changing it.

**Check:** the browser created a separate project with its own ID, the GUI saved an edit, and the LLM can read that exact new project. The original walkthrough project is unchanged.

## 5. Create another new project with your LLM

Ask your connected assistant:

> Read Rebeca's reference and capabilities. Create a new project named “Dilution AI” with project ID `dilution-ai`, using the reference's working dilution starter. If that ID already exists, report the collision rather than updating it. Change the input-screen introduction to mention preparing assay samples. Save the complete source, validate statically and preview it. Report its project ID, draft version and validation result. Do not publish, build, execute or deploy.

Return to **Projects** in the browser to refresh the list. Open **Dilution AI**. Inspect its workflow and introductory text in **Design**. Change the calculation button label in the GUI, apply the properties and save. Ask the assistant to reread the project and confirm this final GUI change.

**Check:** the LLM created a distinct project that the webapp can open and edit, and the LLM can read the browser's subsequent edit. The existing projects are unchanged.

## Record the outcome

Complete the [walkthrough observation sheet](walkthrough-observation.md). Record time, interventions and blockers for each stage. Mark authoring, numerical execution and live Canvas acceptance separately. Automated tests, CLI simulation and maintainer browser checks support development; they do not replace a participant completing this walkthrough.

Importing source is an optional additional task after these five stages; see [control-panel instructions](control-panel.md). Deployment and installation setup are a separate journey in [connection setup](connections-onboarding.md), [Build & test](build-test.md) and [deployment controls](deployments.md).

For workload limits and numerical assumptions, see [workload fit](workload-fit.md) and the [starter README](../examples/dilution-calculator/README.md).
