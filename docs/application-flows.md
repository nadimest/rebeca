# Workflows, screens and the visual designer

Create a project using **Lab tools · workflows with screens**, then open **Design**. Choose a workflow to see the complete user journey: screens, actions, conditions and explicit reusable computation calls. There is no separate Pages catalog. Each screen belongs to its workflow.

Choose **Add step → Screen** to add a screen node. **Edit screen** opens its visual block editor; the breadcrumb returns to the owning workflow. Insert blocks, edit their properties and move them with drag handles or the inspector's accessible position controls. Sections arrange children side by side. Screen buttons select a **Next workflow step** in the same workflow. The graph shows a labeled output port for each button. Connect it by dragging to a node, or activate a port with Enter/Space and select a destination. Conditions expose distinct Yes/No ports.

**Create workflow → New workflow** creates a journey with an initial screen. **New reusable subflow** creates explicit computation with input/output contracts; it cannot contain screens. **Switch workflow** is a navigation node that shows another workflow's start screen. Shared computation is optional; screens are not shared across workflows.

**Save changes** writes the shared source with an expected draft version, preserving Python and other files. YAML formatting/comments can change. Unsaved navigation guards and source/design conflicts still apply. Graph positions persist only in browser session storage; rearranging, zooming or resetting layout does not edit source or require a save. Static previews never execute actions.

## Source model

```yaml
schema_version: 3
name: Plate tool
actions:
  calculate: actions:calculate
initial_workflow: plate
workflows:
  plate:
    name: Plate analysis
    start: configure
    nodes:
      configure:
        type: screen
        name: Configure plate
        components:
          - {id: plate, type: text_input, label: Synthetic plate ID}
          - {id: run, type: button, label: Calculate, next: calculate}
      calculate: {type: action, action: calculate, next: results}
      results:
        type: screen
        name: Review results
        components:
          - {id: result, type: text, text: No result yet., bind: result}
          - {id: revise, type: button, label: Change inputs, next: configure}
```

```python
def calculate(ctx):
    ctx.state["result"] = f"Calculated for {ctx.input('plate')}"
    return {}
```

Workflow/node IDs use 1–80 letters, numbers, underscores or hyphens. Every component ID is unique across the application, including nested sections. Buttons target a node in their owning workflow. State and input values persist across screens; only the active screen's buttons and submitted input IDs are accepted. An ending screen may show results without buttons.

| Node | Fields and behavior |
| --- | --- |
| `screen` | `components`, optional `name`; render and wait for a button interaction |
| `action` | `action`, `next`; call a declared Python handler |
| `branch` | `value`, `equals`, `then`, `else`; compare explicit JSON values |
| `subflow` | `flow`, `inputs`, `outputs`, `next`; call a reusable computation |
| `workflow` | `workflow`; show that workflow's start screen |
| `end` | `outputs`; return declared outputs, only in reusable subflows |

A binding has exactly one source: `{input: component-id}`, `{state: key}`, `{param: name}` or `{literal: value}`. JSON booleans and numbers are distinct. A reusable subflow declares lists of input/output names; each End returns all declared outputs. Callers map parameters to bindings and returned values to state keys. Python reads parameters through `ctx.parameters`. Prefer explicit parameters for reusable computation. See [the complete demo](../examples/workflow-tools/rebeca.yaml).

## Session and run semantics

The graph describes a whole journey. Reaching a screen persists the session's position and waits; it does not execute downstream actions. Clicking a button starts one bounded interaction, which stops at the next screen. A loop must cross such a wait. Within-run cycles, recursion, arbitrary expressions and screen-containing reusable subflows are rejected. Navigation evaluates without importing Python or allocating compute; a computation run uses one existing isolated invocation. Intermediate nodes are not independently durable jobs. Graph actions cannot submit background jobs.

Compilation derives interaction plans in memory; the schema-3 document remains the source of truth. Internal screen positions are `workflow::screen`; explicit invocation/fixture operation IDs are `workflow::screen::button`. Duplicate events retain their original result. Position, inputs and state commit atomically; saved completion/recovery and release pins continue to apply. Workers cannot return screens outside the current interaction's terminal destinations. This adds no session expiry/completion lifecycle.

Workflows have at most 100 nodes. An application supports at most 100 screens and 100 interaction/subflow plans, with the existing 500-step/run and 16-level subflow limits. New projects use schema 3; the designer does not migrate old page/flow drafts.

## Components

Text/Markdown, buttons, text inputs, selectors and entity search remain available. Workflow screens support:

- `section`: `children` rendered side by side.
- `chip`: `value` is an entity ID; optional `bind` reads its value from state.
- `select_multi` / `entity_search_multi`: array-valued inputs.
- `dropdown` / `dropdown_multi`: `dropdown_id` references a Benchling registry dropdown.
- `file_upload`: `file_types` is a list of extensions; `max_files` is 1–10. Inputs are blob-reference arrays. This does not download files automatically.
- `table`: `name` and `data_frame_id` reference an existing data frame. This does not create data frames or implement a spreadsheet editor.

A text component's optional `bind` reads a state key, falling back to its declared text. All Python text updates target declared text IDs. Preview can select any screen, but never runs actions or resolves live data, dropdown options, uploads or table rows. Benchling is responsible for actual block rendering; the panel is an approximation.

## Verification

```sh
rebeca check examples/workflow-tools/rebeca.yaml
rebeca simulate examples/workflow-tools/rebeca.yaml --events examples/workflow-tools/events.json
rebeca dev examples/workflow-tools/rebeca.yaml
```

`check` is static. `simulate`/`dev` execute explicitly selected trusted local Python. They are not hosted sandboxes. For real release execution, use the existing Modal build/invocation path or [the explicit CI build/fixture flags](git-projects.md).


## Visual approximation

The screen editor, source preview and graph screen cards share one inert renderer. It approximates the supported [Benchling block examples](https://docs.benchling.com/docs/app-canvas-block-reference), reviewed on 2026-10-26: blue action buttons, bordered text/search/select controls, entity chips, upload areas, Markdown and data-frame table skeletons. Section children are inline; independent blocks stack. IDs and bindings appear as editing aids around selected/hovered blocks. Registry options, entity labels and data-frame rows are not resolved locally. The table is an explicit structural placeholder, not fabricated scientific data.

Markdown uses a bounded DOM-text renderer for headings, emphasis, inline code, horizontal rules and link styling. Source HTML stays literal, and preview links do not navigate. Controls are inert: selecting or dragging them edits the definition and never executes an action, uploads a file or queries Benchling. This visual review does not establish new live component compatibility.
