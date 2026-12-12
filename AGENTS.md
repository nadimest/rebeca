# Development contract

- Read docs/product-brief.md and docs/decisions before implementation.
- Keep Benchling payloads and Modal APIs inside adapters.
- The declarative application definition and Python actions together are the source of truth; generated IR is derived.
- Never execute application code merely to validate its declarative schema.
- Keep the self-hosted runtime independent of REBeCA Cloud.
- Validate boundaries with meaningful fixtures and integration checks. A local emulator does not establish live Benchling compatibility.
- Do not invent supported Benchling components, permissions, webhook verification methods, or installation APIs. Verify current official documentation and record results.
- Do not commit tenant data, credentials, or raw production webhook payloads.
