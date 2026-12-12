# ADR 004: Shared Benchling installation and workflow routing

Status: accepted for a narrow local two-workflow proof; hosted architecture remains proposed. The user authorized implementation after reviewing this proposal. This would extend the product brief's initial one-app-per-project model rather than silently replacing it. Self-hosted projects may retain their own app definitions.

## Verified platform distinction

A Shareable App has a global definition, versioned features/configuration declarations, and separate tenant installations. Installations on the same version share that version's feature declarations; these are not arbitrary per-tenant declarations. Customers can run different app versions as upgrades are explicit. Adding customer workflows as new shared feature declarations would require shared app versions rather than only a tenant-local workflow change.

Benchling configuration declares a common shape; admins set tenant installation values such as schema/project mappings. A Canvas feature is an entry point, not a fixed rendered screen. The backend creates/patches each Canvas's blocks dynamically. A webhook identifies the installation, tenant, feature and Canvas/resource context. These facts permit a REBeCA workflow router; Benchling does not provide that router automatically.

Sources: [Shareable Apps FAQ](https://docs.benchling.com/docs/global-apps-faq), [Managing Apps](https://docs.benchling.com/docs/managing-and-sharing-benchling-apps), [App Manifest](https://docs.benchling.com/docs/app-manifest-reference), [App Configuration](https://docs.benchling.com/docs/app-configuration), [Canvas guide](https://docs.benchling.com/docs/introduction-to-app-canvas).

## Proposed experience

Start with one shared REBeCA definition and a stable generic notebook Canvas feature. Install REBeCA once per customer tenant. Keep workflow definitions and Python actions in their own projects, and publish pinned project revisions to an installation-scoped REBeCA deployment registry.

When a new Canvas is created, resolve its trusted installation and the interacting user's permitted workflows. If context identifies exactly one allowed workflow, render it directly. Otherwise render a workflow selector and an Open button. This selector is part of the initial Canvas, not a Benchling installation step and not a new shared feature for each workflow.

After selection, authorize the chosen workflow server-side, persist a binding, and replace the launcher with that project's rendered blocks. Later events resolve the saved binding without repeating the choice. Workflow selection never grants permission by itself.

The binding includes authenticated tenant, installation, app and Canvas identity plus workflow ID, pinned source revision, runtime and configuration version. Resource context can help select a default but must not make two canvases on the same resource share a binding inadvertently. All registry lookups and action execution must retain the existing tenant/installation isolation boundary.

The canonical workflow source remains rebeca.yaml plus actions.py. A project does not execute merely to validate or register its declaration. The outer launcher/router is infrastructure; it must not alter or combine customer Python files. Application code executes with installation-scoped credentials in the existing isolated runtime model, not with control-plane secrets or a user's management token.

Use Benchling installation config for platform bindings and defaults. Keep evolving workflow catalogs, deployment records and per-Canvas selection in REBeCA. Benchling Canvas `data` is documented as app-managed JSON (maximum 5 KiB), but it should only carry a reference if needed; server-side authorized bindings remain authoritative. Persist project revisions so an existing Canvas does not silently change behavior when a workflow is redeployed.

## Tradeoffs and alternatives

| Model | Benefit | Cost |
| --- | --- | --- |
| Shared REBeCA app with stable launcher feature | One installation; tenant-specific catalogs and arbitrary rendered workflow experiences | REBeCA owns selection, routing, authorization and per-workflow isolation; workflows share one Benchling app identity/access boundary |
| Separate Benchling definition per workflow/product | Native named feature entries, separate app permissions/audit identity and app-version lifecycle | Customers install/upgrade multiple apps; provisioning and secrets are more involved |

For an install-once product, prefer the stable launcher. Use separate app definitions when native picker entries, independent permissions, audit identity or release approval boundaries justify them. A separate shared app can still be created once in the provider's home tenant and installed by multiple customers; it need not be recreated per customer.

## Evidence and next gate

Definition creation and unshared metadata version updates passed on a disposable app. Its private recovery receipt is ignored by Git. The probe was not installed/shared and contains no features. Full feature/configuration payload compatibility, installation, permissions and a real Canvas launcher/render/interaction path still need a live pilot. Nested V3 feature schemas were not fully retrieved, so no guessed request was sent.

The narrow local router now demonstrates two synthetic workflows through one feature, saved bindings, revision pinning, restart recovery and rejected cross-installation/user selections. Signed HTTP integration and browser preview pass. The launcher manifest was published/read back on a real disposable definition. Live installation, runtime-token acquisition and the two-Canvas browser test passed on 2026-10-19: seven signed deliveries completed, both workflows rendered and ran, and page reload/backend restart retained their bindings and state. The analysis used a synthetic text input instead of plate search. This does not broaden hosted/self-hosted execution guarantees. See [shared launcher](../shared-launcher.md).
