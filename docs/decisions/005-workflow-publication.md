# ADR 005: Independent workflow publication and deployment

Status: accepted for local self-hosted operation; isolated builds/execution and hosted storage remain deferred.

Workflow projects contain their declaration, Python actions and dependency metadata separately from the platform. Publication statically validates source and atomically snapshots a content-addressed artifact. Generated IR is not a publication source. Neither action imports nor dependency builds run during validation or registration.

`RegistryStore` separates workflow identity/revision/deployment queries from the router. SQLite is the first implementation and supports a CLI publisher alongside the existing single-owner local receiver. Installation access is stored with the deployment, scoped by tenant, installation and app definition, with an explicit user allowlist or all-users policy. These are local administrative records, not a new claim about Benchling permissions or provisioning APIs.

The router reads the registry while running. New selections pin the selected source, runtime and configuration versions into the existing scoped Canvas binding store. Previously bound Canvases retain their code when a new revision is deployed. Current access policy is rechecked on every routed event, including old bindings. Deployment rollback selects a previously published revision for future bindings; state migration is not implied.

The YAML catalog remains an explicit startup bootstrap, not the source of truth for registry-driven operation. Omit it once publication/deployment is managed through the CLI. Source snapshots and binding/runtime stores from the earlier proof are retained. Source artifacts must remain available while referenced by bindings; garbage collection is deferred.

Dependency metadata is versioned with source, but the trusted local runner uses its existing environment. This does not satisfy ADR 003's hosted execution isolation requirement. Durable receivers, isolated workers and dependency build artifacts are the next boundary, not a dashboard. Self-hosted registry/publication/deployment primitives require no commercial backend. The paid offering can operate hosting, connections, deployments, secrets and management services on these primitives.

See [workflow publication](../workflow-publication.md) for commands, acceptance evidence and limits.
