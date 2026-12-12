# 026 — File explorer and on-demand source tabs

Status: implemented 2026-11-01 at the user's request. Updates the Code presentation in ADR 025.

Code uses a VS Code-style workspace: a collapsible file/folder explorer on the left, a dark syntax-colored editor with line numbers on the right, a file breadcrumb and a compact cursor/language status bar. Files open in tabs only when selected. Tabs are closable; duplicate basenames include their parent paths. The explorer and tabs support keyboard navigation. Preview remains optional.

Closing a tab retains its edits in the in-memory project file map, with dirty markers in the explorer and the existing header Save changes action. Saving includes closed files. Project navigation and browser reload retain the existing unsaved-change guards. Tab state and per-file selection/scroll positions are local to the current project visit; there is no new persistence or recovery promise. Archived projects allow inspection and tab management while keeping the source read-only.

The workspace reuses packaged Prism grammars for Python, YAML/YML, TOML and JSON and the native textarea/token overlay. Unknown extensions and oversized inputs fall back to plain text. Source remains literal text, never HTML. Line-number and token scrolling track the textarea, including resizing. The implementation adds packaged code.js/code.css under the existing asset allowlist/CSP, without a new dependency, CDN, execution path, Cloud requirement or source-format change.

Validation: 232 regression tests pass, including the panel asset routes; the wheel builds with both new assets. Disposable browser checks cover empty initial tabs, nested folders, duplicate basenames, file switching/closing/reopening, saving an edited closed file, optional preview, literal markup, archived read-only source, and gutter alignment during scrolling/resizing. Desktop, 760px and 430px layouts have no horizontal document overflow; the explorer can collapse for editing at narrow widths. A Python import marker remains absent after static authoring/preview. No source is published and no compute is allocated.
