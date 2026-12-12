"""Static Python/metadata contract. Never import, evaluate or run project source."""

import ast
import tomllib

from .model import DefinitionError


class SourceError(DefinitionError):
    def __init__(self, message, *, file, line=None, column=None, code="invalid_structure"):
        super().__init__(message)
        self.file, self.line, self.column, self.code = file, line, column, code


def handler_contract(tree, actions):
    functions = {}
    for item in tree.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.setdefault(item.name, []).append(item)
    for binding in actions.values():
        name = binding[8:]
        candidates = functions.get(name, [])
        if not candidates:
            raise SourceError(
                f"Handler not found: {binding}", file="actions.py", code="missing_handler"
            )
        function = candidates[-1]
        if len(candidates) != 1:
            raise SourceError(
                f"Handler {binding} has multiple top-level definitions",
                file="actions.py",
                line=function.lineno,
                code="ambiguous_handler",
            )
        args = function.args
        positional = args.posonlyargs + args.args
        if (
            (not positional and args.vararg is None)
            or len(positional) - len(args.defaults) > 1
            or any(default is None for default in args.kw_defaults)
        ):
            raise SourceError(
                f"Handler {binding} must accept one positional Context without other required arguments",
                file="actions.py",
                line=function.lineno,
                column=function.col_offset + 1,
                code="handler_signature",
            )


def project_files_contract(root, files):
    for path in files:
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=path.relative_to(root).as_posix())
    try:
        metadata = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise SourceError(str(exc), file="pyproject.toml", code="invalid_dependencies") from exc
    project = metadata.get("project")
    if not isinstance(project, dict) or not isinstance(project.get("dependencies"), list):
        raise SourceError(
            "Workflow pyproject.toml must declare project.dependencies",
            file="pyproject.toml",
            code="invalid_dependencies",
        )
    if any(not isinstance(d, str) or not d.strip() for d in project["dependencies"]):
        raise SourceError(
            "Workflow dependencies must be nonempty strings",
            file="pyproject.toml",
            code="invalid_dependencies",
        )
