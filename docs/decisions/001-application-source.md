# ADR 001: Application source

Status: proposed; validate through examples before freezing the API.

An app has rebeca.yaml for configuration and declarative Canvas structure, actions.py for Python business logic, and pyproject.toml for dependencies. Both AI and the future visual editor modify the same declarative document. The visual editor binds existing actions and preserves Python files.

Compilation produces a versioned internal representation. It is a derived artifact, not an independently edited source. Arbitrary Python is not round-tripped through the visual editor.

Component IDs and action references must be stable and validated. Schema versions and migrations are explicit. Dynamic UI extensions remain an open design question; do not implement them until a real example needs them.

Static checks validate declared structure without importing action code. Separate runtime checks validate handler registration inside an appropriate execution boundary.
