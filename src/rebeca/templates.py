from pathlib import Path

DEFINITION = """schema_version: 3
name: hello-canvas
actions:
  greet: actions:greet
initial_workflow: hello
workflows:
  hello:
    name: Hello
    start: main
    nodes:
      main:
        type: screen
        name: Greeting
        components:
          - {id: status, type: text, text: Ready to run.}
          - {id: greet-button, type: button, label: Say hello, next: greet}
      greet: {type: action, action: greet, next: main}
"""

ACTION = """from rebeca import Context


def greet(ctx: Context):
    ctx.state["clicks"] = ctx.state.get("clicks", 0) + 1
    return ctx.update(status=f"Hello from REBeCA! Click {ctx.state['clicks']}.")
"""


def initialize(directory: Path):
    # Refuse any existing directory so initialization never overwrites user files.
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "rebeca.yaml").write_text(DEFINITION)
    (directory / "actions.py").write_text(ACTION)
    (directory / "pyproject.toml").write_text(
        '[project]\nname = "hello-canvas"\nversion = "0.0.1"\nrequires-python = ">=3.11"\ndependencies = []\n'
    )
    (directory / "AGENTS.md").write_text(
        "Read the REBeCA authoring guide. Edit rebeca.yaml for UI and actions.py for logic. Run rebeca check before simulating.\n"
    )
