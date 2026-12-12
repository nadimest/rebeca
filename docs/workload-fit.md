# Is my workflow a fit?

Current scope, 2026-11-07. Rebeca authors applications using a declarative Canvas definition, Python actions and dependency metadata. It does not automatically turn an arbitrary notebook into a working application.

| Good starting point | Needs adaptation or is not available yet |
| --- | --- |
| Small calculations with form inputs and text results | Turnkey `.ipynb` import, notebook editing and generic notebook execution |
| Explicit, bounded Python actions | Arbitrary long-running/background jobs inside workflow graph actions |
| Python 3.12 and supported public binary-wheel dependencies in the isolated release profile | Private package indexes, source builds and arbitrary custom images in that profile |
| Network-blocked computation with explicit inputs | Arbitrary external API calls from isolated actions |
| Narrow declared custom-entity reads/scalar assignments through the scientific broker | General Benchling SDK access from the action or assumed user-level object permission propagation |
| Source exports and operator-linked exact-commit Git workflows | Managed Git-provider credentials, automatic PRs and remote repository sync |
| Self-hosted build/test/deploy controls | Self-service Cloud execution, deployment and remote MCP |

Trusted-local `dev` and `simulate` execute selected local Python and are not evidence that a workload will work under the isolated release profile. The current panel shows its configured action/resource limits before execution; a starter's successful local run does not prove release compatibility.

File-upload blocks carry references; they do not automatically download input files. Data-frame table blocks reference existing frames; they do not create reports or spreadsheets. Source publication is separate from computation and deployment. See the relevant adapter guides for detailed constraints, and use explicit live acceptance before making customer compatibility claims.

Rebeca's local panel is operator-only and must not be exposed as a hosted multi-user application. Managed authoring has its own authentication boundary; it does not yet provide the full managed operation promise.
