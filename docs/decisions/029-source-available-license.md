# ADR 029: Elastic License 2.0 for the public core

Status: superseded by [ADR 030](030-mit-services-led-release.md) on December 12, 2026. The text below records the earlier November 8 decision.

## Decision

License the public Rebeca core under the unmodified Elastic License 2.0 (ELv2), with SPDX identifier `Elastic-2.0`. This supersedes the earlier Apache-2.0 proposal and pending-license statements in historical plans.

Describe the project as source-available and free to self-host subject to ELv2. Use source-available terminology for current product and publication claims. The earlier open-source descriptions record the previous direction.

ELv2 permits use, modification, and self-hosting, including internal business use. It restricts third-party hosted or managed services that expose a substantial set of Rebeca's features, circumvention of license-key functionality, and removal of notices. The root [LICENSE](../../LICENSE) contains the governing terms.

## Commercial boundary

Keep Cloud-specific code in the private repository. The self-hosted runtime continues to work independently of Cloud, with the existing source and execution contracts.

Separate commercial permission can authorize third-party hosting. The owner retains the rights they hold in their own code; third-party components and outside contributions retain their respective rights. This decision doesn't create new ownership rights or establish that a provenance audit has been completed.

Before accepting outside contributions, establish contribution terms that support the intended commercial operation, future licensing decisions, and a possible business sale. No contributor agreement or copyright assignment is created by this decision.

## Distribution

Retain the existing MIT license for the bundled Prism syntax code. Include LICENSE, NOTICE, and the Prism notice in source and wheel distributions. The package license expression is `Elastic-2.0 AND MIT` to describe both the Rebeca code and its bundled third-party code.

Use setuptools 77 or newer for SPDX expressions and explicit license-file metadata. Application code isn't executed to verify the license or package metadata. This license change doesn't publish a repository, upload a package, or deploy a runtime.

## Verification

Source and wheel builds passed. Both artifacts contain the exact LICENSE, NOTICE, and Prism notice bytes, and both report `License-Expression: Elastic-2.0 AND MIT`. The wheel also retains the original Prism notice beside the syntax bundle. The locked dependency check, local documentation links, and diff whitespace checks passed. No application actions or live services were run for this change.

## References

- [Official ELv2 text](https://www.elastic.co/licensing/elastic-license)
- [Official source copy](https://raw.githubusercontent.com/elastic/elasticsearch/main/licenses/ELASTIC-LICENSE-2.0.txt)
- [SPDX identifier](https://spdx.org/licenses/Elastic-2.0.html)
- [Setuptools license metadata](https://setuptools.pypa.io/en/latest/userguide/pyproject_config.html)
