"""Application projects and reproducible Git-to-release CI entry points."""

import argparse
import json
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path(".rebeca/workspace"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    create = commands.add_parser("create")
    create.add_argument("project_id")
    create.add_argument("--name", required=True)
    create.add_argument("--tag", action="append", default=[])
    edit = commands.add_parser("edit")
    edit.add_argument("project_id")
    edit.add_argument("--version", type=int, required=True)
    edit.add_argument("--name")
    labels = edit.add_mutually_exclusive_group()
    labels.add_argument("--tag", action="append", help="Replace tags; repeat for multiple labels")
    labels.add_argument("--clear-tags", action="store_true")
    for command in ("import", "link", "ci"):
        item = commands.add_parser(command)
        item.add_argument("project_id")
        item.add_argument("--repository", type=Path, required=True)
        item.add_argument("--ref", default="HEAD")
        item.add_argument("--subdirectory", default="")
        if command == "link":
            item.add_argument("--version", type=int, required=True)
        else:
            item.add_argument("--name", required=True)
            item.add_argument("--tag", action="append", default=[])
        if command == "ci":
            item.add_argument("--publish", action="store_true")
            item.add_argument(
                "--build", action="store_true", help="Explicitly allocate a Modal environment build"
            )
            item.add_argument("--app", default="rebeca-development")
            item.add_argument(
                "--events",
                type=Path,
                help="Explicit isolated fixture tests after --build; never uses a scientific broker",
            )
            item.add_argument(
                "--output", type=Path, help="Write the JSON receipt for a CI artifact"
            )
            item.add_argument("--request-id", help="Stable CI retry identity")
            item.add_argument(
                "--deploy", help="Activate on this configured target after successful tests"
            )
            item.add_argument("--target-version", type=int)
            item.add_argument("--deployment-version", type=int)
            item.add_argument("--users", help="Comma-separated Benchling user IDs, or *")
            item.add_argument("--note")
            item.add_argument("--timeout", type=int, default=1800)
    for command in ("status", "sync", "patch"):
        item = commands.add_parser(command)
        item.add_argument("project_id")
        if command == "sync":
            item.add_argument("--version", type=int, required=True)
            item.add_argument("--commit", required=True)
        if command == "patch":
            item.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    store = None
    try:
        if args.command == "ci":
            from .pipeline import run_pipeline

            if args.users and args.users != "*":
                args.users = args.users.split(",")
            result = run_pipeline(args)
            if args.output:
                args.output.write_text(json.dumps(result, indent=2) + "\n")
            print(json.dumps(result, indent=2))
            return 0 if result["status"] == "succeeded" else 1
        from .authoring import DraftStore, validate_source
        from .git_adapter import GitAdapter, GitService
        from .projects import ProjectService

        store = DraftStore(args.state_dir / "drafts.sqlite3")
        projects, git = ProjectService(store), GitService(store)
        if args.command == "list":
            result = {"projects": projects.list()}
        elif args.command == "create":
            from .authoring_api import reference

            result = projects.create(
                args.project_id, args.name, reference()["example_files"], args.tag
            )
        elif args.command == "edit":
            result = projects.update(
                args.project_id,
                args.version,
                name=args.name,
                tags=[] if args.clear_tags else args.tag,
            )
        elif args.command == "link":
            result = git.link(
                args.project_id, args.version, args.repository, args.ref, args.subdirectory
            )
        elif args.command == "import":
            snapshot = GitAdapter(args.repository).snapshot(args.ref, args.subdirectory)
            validation = validate_source(snapshot["files"])
            if not validation["valid"]:
                print(json.dumps(validation, indent=2))
                return 1
            draft = projects.create(args.project_id, args.name, snapshot["files"], args.tag)
            git.link(
                args.project_id, draft["version"], args.repository, args.ref, args.subdirectory
            )
            # Pin the source read, even if a branch advanced between import and linking.
            with store.db:
                store.db.execute(
                    "UPDATE git_sources SET base_commit=?,base_files=? WHERE workflow_id=?",
                    (snapshot["commit"], json.dumps(snapshot["files"]), args.project_id),
                )
            result = {
                "project_id": args.project_id,
                "commit": snapshot["commit"],
                "version": store.read(args.project_id)["version"],
                "validation": validation,
            }
        elif args.command == "status":
            result = git.preview(args.project_id)
        elif args.command == "sync":
            result = git.sync(args.project_id, args.version, args.commit)
        else:
            result = git.patch(args.project_id)
            if args.output:
                args.output.write_text(result["patch"])
        print(json.dumps(result, indent=2))
        return 0
    except ImportError:
        parser.exit(
            1, "Install the Modal adapter for builds/isolated tests: uv sync --extra modal\n"
        )
    except (ValueError, OSError, StopIteration) as exc:
        parser.exit(1, f"Project operation failed: {exc}\n")
    finally:
        if store:
            store.close()
