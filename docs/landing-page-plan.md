# Rebeca landing page

> Superseded launch direction (December 12, 2026): [ADR 030](decisions/030-mit-services-led-release.md) selects MIT, a useful public developer preview, and scoped implementation services. No additional features, Cloud delivery, or open-core packaging are prerequisites for release. The plans and licensing references below record earlier decisions.

Build brief for a separate session. The first release is one public page for Benchling teams. A visitor should understand what they can build, see it working in a real notebook, and be able to request an invitation to the Rebeca Cloud closed beta.

The primary audience is a scientist or scientific software developer who has a particular workflow in mind. The first signal of success is 3 conversations with Benchling teams that can describe a workflow they want to try.

## Direction

Make the page feel like a well-edited lab notebook. Use a warm paper background, dark ink, and Rebeca indigo for links and the main button. Start with Instrument Sans and restrained monospace for figure labels. A large left-aligned headline sits beside one real Benchling Canvas image, with a thin border and a small figure caption. Carry the same typography, rules, and spacing into the form.

The distinctive detail is the connection between a lab instruction and the app it becomes. In the example section, pair a real edit, “Show a reminder below 2 µL,” with the corresponding reminder in the verified Canvas. Let the actual interface supply the detail. Leave decorative gradients, floating UI tiles, stock lab imagery, and scroll effects out of the first pass.

Lovable’s design team describes turning requests into creative briefs, sharing brand assets and rules, and refining prototypes in the medium where they’ll ship. Borrow that process. Fix the audience, headline, evidence, and action in this brief. In the next session, try two quick hero compositions with the same real content: the split layout above and a stacked layout with the figure directly below the headline. Compare them in the browser, pick one, and tune type, crop, and spacing. [Lovable’s creative workflow](https://lovable.dev/customers/lovable-design) · [Lovable on design systems](https://lovable.dev/blog/2025-01-24-reinventing-design-systems)

## Page and working copy

| Section | What goes on the page |
| --- | --- |
| Header | Rebeca wordmark and a **Request beta access** link that jumps to the form. |
| Hero | **Build custom apps that live inside Benchling.** Start with a working example, edit it visually or with your own AI assistant, and give your team an app they can use in the notebook. Primary action: **Request beta access**. Secondary action: **Watch the 1-minute demo**. |
| Demo and example | Lead with a still of the real dilution app in its notebook. The recording shows the Canvas, the visual editor, and the external assistant reenactment. Under it, use the reminder change as a short, concrete example of editing the same app. |
| Closed beta | **Bring a workflow you want to build.** Rebeca Cloud is in development. I’m looking for Benchling teams to try it, starting with one workflow. Tell me what you’d like to build and I’ll be in touch about beta access. |
| Footer | Link to the self-hosted version once its public URL is verified. Describe it as **source available under ELv2**. Keep privacy and contact links easy to find. |

On mobile, put the headline and both actions before the figure. Use a real still that shows the app’s notebook context without making the product text too small. Play the recorded 4:5 video on demand with usable controls and provide a short text equivalent for the visual story. Keep “Recorded demo” visible near playback so the clock in the footage reads as part of the recording. Keep the assistant reenactment label in the video.

The Cloud offer is invitation-based recruitment for a future managed service. Present managed setup and operation as the direction of the beta. The demonstrated workflow ran in a development tenant, and hosted execution and deployment are still pending. [Launch plan](launch-plan.md) · [Demo verification](verification/2026-11-08-canvas-preview-recording.md)

## Beta form

- Work email, required. Accept valid addresses without imposing a company-domain filter.
- Organization, optional.
- “Does your team use Benchling?” with **Yes**, **Evaluating it**, and **No**.
- “What app or workflow would you like to build?” Required, with a short text limit and a hint to describe the task without including lab data or credentials.

Submit with **Request beta access**. On a confirmed save, show “Thanks. I’ll get in touch to learn about your workflow and discuss beta access.” Keep the entered answers if a submission fails so the visitor can retry.

Store the requests privately for founder review. The endpoint validates answers server-side, limits spam, and handles retry duplicates. Keep applicant records separate from Cloud accounts and workspace data. The person reviewing requests needs a reliable way to find new entries and follow up. Add a short notice about who receives the information and how it’s used, based on the actual storage and review setup chosen for launch.

## Build and review in the next session

1. Start in the private sibling `rebeca-cloud` repo. Put the public site in `website/` and give it an independent deploy target. Use a small static page and one form endpoint. The public site can grow into Rebeca’s main website. The Cloud workspace can have its own app subdomain when it’s ready for invited teams. Choose the actual domain, hosting, and private form storage during implementation.
2. Pull the final recording from the local `rebeca` checkout at `.rebeca/preview-video/20261108/v3-motion/`. Use `rebeca-canvas-motion-small.mp4` for the initial web build. Pick a clean cover frame with the notebook and app visible. Check it and the burned-in captions at phone size, and review the video’s contact card and any identifiers before publishing. Copy only reviewed public assets into the site build. See the [demo verification](verification/2026-11-08-canvas-preview-recording.md) for the recording scope.
3. Review both hero compositions at desktop and phone widths with the actual copy and still. Keep the one where a new reader can say what Rebeca does and where the app runs after a quick glance. Check at 375 px and a wide desktop viewport, then make one focused pass for typography, image crops, and CTA placement.
4. Before sharing the URL, test video playback and the form on desktop and phone. Check keyboard navigation, visible focus, field errors, a failed submission, and a successful synthetic request that the reviewer can retrieve. Confirm public links resolve and check that the Cloud copy matches the release status. Then use the landing URL in the LinkedIn post and public README.
