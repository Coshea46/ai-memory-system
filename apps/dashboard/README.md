# Owner dashboard

Gateway serves the files in `src/` directly on its private admin origin. No frontend build or package installation is needed. Start with [Gateway setup](../../services/gateway/README.md), [Mail setup](../../services/mail/README.md) and the [owner API](../../docs/services/mail-api.md).

On a fresh installation open **Overview** and choose **set up a service**. In **Services** choose **Mail**. After the provider confirms the account, sync waits for a range and **start sync**. **AI Access** works before Mail setup. Use **add LLM** and save the one-time credential in a compatible client. Listing MCP tools verifies connectivity without reading an email. Use the Mail tile to choose specific inboxes. Set approval and response retention in the LLM’s **Advanced Settings**. The menu next to the LLM name has connection help, copying, rotation for managed credentials and revocation.

The optional MCP help covers [Codex CLI](https://developers.openai.com/codex/mcp/) and [VS Code](https://code.visualstudio.com/docs/agents/reference/mcp-configuration). Check the transport, authorization headers and runtime used by your client before connecting it. The dashboard reports authenticated requests observed by Gateway. It cannot determine whether a client is currently online or a hosted conversation will resume.

## Development

- `app.js` registers the available services. The hubs, Activity filter and settings finder use that registry. `mail.js` owns provider setup and the Mail-specific permission controls.
- `ui.js` builds elements from text nodes. Keep server text out of HTML, URLs and browser storage. Persistent browser state consists of the guide visibility preference. A tab can remember opaque navigation IDs during provider setup. Gateway enforces all authorizations.
- The walkthrough slot in `overview.js` currently contains a decorative illustration beside the written guide. No video or player is bundled.
- From this directory run `npm test` with Node 20 or newer for the local registry, ranking and image tests. From the repository root, use the synthetic [browser integration test](../../tests/integration/test_dashboard.py) with its optional [dependencies](../../tests/integration/requirements.txt) and Playwright Chromium installed. It uses intercepted requests and disposable databases. Set `DASHBOARD_SCREENSHOTS` to a temporary directory to inspect these synthetic screens. Avoid browser traces and network captures containing temporary credentials.

## Local assets

The [Inter](https://github.com/rsms/inter) Latin variable font is from `@fontsource-variable/inter` 5.3.2 under the [SIL Open Font License](src/Inter-LICENSE.txt). The selected SVG marks in `src/icons` are from [Lobe Icons](https://github.com/lobehub/lobe-icons), `@lobehub/icons-static-svg` 1.107.0, under its [MIT license](src/icons/LICENSE.txt). Product names and trademarks belong to their respective owners. Marks are for identification only. Other icons, including the generic three-dot fallback, are local dashboard drawings.
