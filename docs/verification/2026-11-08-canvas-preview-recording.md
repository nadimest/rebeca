# Rebeca preview played inside a real Benchling Canvas

Date: 2026-11-08. Synthetic development demonstration, recorded through Codex's built-in browser.

## Story and two takes

The owner clarified the product message: make custom apps that live inside Benchling simpler to build and change. The revised captions lead with the app, then show visual authoring and an LLM editing the same project. Python remains an implementation option within the app story.

The first take is a 60-second, captions-only presentation using the real Rebeca browser captures and the earlier synthetic Canvas results. The second take records that presentation playing through a Markdown image inside the already-loaded Rebeca Canvas. The Canvas picker and other installed apps are excluded.

## Source and playback boundary

A dedicated local project, `preview-player-20261108`, contains a schema-3 ending screen with one text component holding a Markdown image URL. It has no Python actions. MCP creation, versioned URL update, static validation, and preview passed. Preview reported no code execution, and its existing renderer produced one MARKDOWN block.

The official [Canvas block reference](https://docs.benchling.com/docs/app-canvas-block-reference) documents Markdown blocks. It doesn't establish MJPEG compatibility. The existing Benchdoom implementation provided the reference pattern: a fixed image URL receiving multipart JPEG frames. An independent disposable playback server was used for this recording; no streaming feature or new Canvas component was added to the public runtime.

Local and public HTTPS checks verified multipart JPEG framing and non-cached responses. The public endpoint exposed only the prepared image stream; local controls rejected cross-origin requests. An initial ngrok endpoint showed a landing page instead of the image in the browser, so it wasn't used in the recording. A temporary Cloudflare Quick Tunnel served the working image response.

## Actual Canvas evidence

The user signed in through Codex's built-in browser and opened the existing synthetic proof entry. A one-off adapter used the configured app credentials and existing Canvas transport to save the current view privately, then temporarily PATCH the renderer's image block into that Canvas. It didn't change the installation, webhook route, release pin, or scientific records.

Browser readback showed a decoded 720 × 900 image inside the real Canvas. Actual playback progressed through the introduction, project creation, workflow designer, GUI label edit, LLM edit, review/test/deploy guidance, and closing card. A continuous 58-second browser frame capture covered the first 55 seconds after the playback countdown, at approximately 5 frames per second; the maximum observed interval was 0.216 seconds. A separate capture of the held closing card completes the edited 60-second export. The export uses camera crops for mobile readability and masks the entry identifier/status area.

The original Canvas blocks and data were restored and verified through both the API and browser readback. The image server and temporary tunnels were stopped. No Modal work was admitted, and no social post, repository publication, or package upload occurred.

## Artifacts and limits

The final 1080 × 1350 H.264 export, smaller 720 × 900 export, thumbnail, first take, and production inputs are under the ignored `.rebeca/preview-video/20261108` directory. Raw captures, temporary image URLs, credentials, and tenant identifiers are excluded from this record.

This establishes playback for this exact development Canvas and browser session. It doesn't establish a supported cross-tenant video component, audio playback, permanent hosting, independent first-use success, or managed Cloud operation. The LLM and GUI authoring captures retain the earlier source-specific limits: a prepared scenario and static pass don't test a new draft's numerical behavior.

## Motion revision prepared

A subsequent owner request added visible streaming motion, a timer, native Start/Pause/Stop buttons, more camera movement, and a realistic external-chat reenactment. Project `preview-player-20261108` version 3 now owns the image and a section containing three native buttons, with three Python actions returning playback state. Static validation and preview passed without execution. The disposable adapter uses the existing trusted LocalRuntime worker boundary only when explicitly running controls; Benchling payloads and API calls remain in that adapter.

Separate synthetic execution checks passed for four signed action transitions, duplicate delivery handling, signature tampering rejection, pause/resume/reset semantics, and canonical native button rendering. The image adapter supplies an actual server UTC clock and actual playback position, while background motion continues when content is paused. The prepared 53-second visual source animates the external-assistant reenactment around the previously performed project edit.

The existing synthetic Canvas temporarily displayed the decoded live image and native buttons, with no selector footage. Recording functioning clicks remains pending: automatic approval review rejected changing the development app's webhook URL because signed tenant/interaction payloads would traverse the temporary Cloudflare tunnel. The owner was asked for explicit approval of that destination and temporary routing change. No replacement route or indirect workaround was used, and the original webhook setting remains unchanged. Local fixtures do not establish live button compatibility. The motion source, safe Canvas preparation screenshot, private adapter/configuration and checks are kept under the ignored `v3-motion` artifact directory.

While routing approval was pending, the original Canvas blocks/data were restored and verified through API readback and the visible original Change inputs screen. The temporary stream server and Cloudflare tunnel were stopped. The captions-only visual revision exports at 1080 × 1350 for 53 seconds; the final live-control camera take remains outstanding.

## Approved live controls and final motion cut

The owner explicitly approved temporary routing of the development app's signed webhooks through the Cloudflare demo tunnel and restoration afterward. The app's existing Stable routing mode was preserved. A fresh temporary HTTPS destination was set through Benchling's Developer Console; the original URL remained in a private backup.

Project `preview-player-20261108` version 4 changed only the temporary image URL and passed static validation and preview. The live adapter reused the existing installation-scoped JWKS verifier and normalized interaction envelope, admitted only the selected synthetic Canvas and three known control buttons to the trusted demo runtime, and rendered the canonical screen after interactions. No new permissions, provider, public runtime component, or Modal deployment was introduced.

Real browser clicks produced Start, Pause, resume (Start), and Stop events. In the final control take, Pause held playback at 4.217 seconds; the subsequent Start event resumed at the same position; Stop reset it to zero. The visible live clock continued advancing during Pause. The first shorter control take omitted resume delivery and was replaced with a slower, verified take. Signed synthetic checks for transitions, duplicate delivery handling, tampering rejection, and pause/resume/reset passed again.

The built-in browser captured 89 frames across the verified 21-second control take and 226 frames across a 53-second story take. No dialogs or menus appeared in admitted frames. The story capture had a 3.119-second capture interval near its beginning; that portion is excluded from the final edit. Four cuts retain the real control clicks and visible effects for 12.4 seconds, followed by 47.6 seconds of story footage. The final 60-second, captions-only export includes eased camera movement, the live timer, subtle stream background motion, and an explicitly labeled external-assistant reenactment. The notebook identifier and top tab title are excluded or masked. Phone-size contact sheets and full-resolution samples were inspected.

The original Canvas blocks and data were restored and verified through API and browser readback. The original webhook URL and selected Stable mode were verified in a reopened configuration dialog after saving. The temporary server and tunnel were stopped, and the temporary viewport override was reset. Final artifacts are `v3-motion/rebeca-canvas-motion.mp4`, `rebeca-canvas-motion-small.mp4`, `poster.jpg`, `mobile-qa.jpg`, and `captions.srt` under the ignored artifact directory. This is evidence for this exact development Canvas, browser and temporary operator adapter, not a general support guarantee for MJPEG or a production deployment.
