# AI Memory System

A self-hosted memory system intended to work across AI assistants without tying personal data to any one provider. The aim is to keep chat records, memories, instructions and other personal data on a Raspberry Pi, and give compatible AI clients selective access through MCP.

## Project status

This is a work in progress. The Gateway, private dashboard and Mail service are implemented. The prototype has been deployed on a Raspberry Pi 400 with 4 GB RAM, but the reliability of its sensitivity detection and the performance of local email processing are still being investigated.

- **Gateway:** authenticates individual MCP connections, enforces their access permissions and records disclosures. The owner can revoke access or require approval for individual requests.
- **Mail:** supports Gmail and Outlook connections, explicit import ranges, incremental synchronisation, a persistent processing queue and local search over permitted excerpts and summaries.
- **Dashboard:** manages inboxes, AI connections, access levels, approvals and local disclosure history.
- **Chat Records and University Utilities:** part of the intended architecture, but not implemented as active services yet. Calendar integration is also planned.

The system is not ready to be relied on for protecting sensitive inboxes. Keeping data and inference local does not prevent an external model provider from retaining information that has already been disclosed to it.

## Repository structure

| Path | Purpose |
| --- | --- |
| [`docs/`](docs/) | System design, service architecture, API contracts and schemas. Start with [architecture.md](docs/architecture.md). |
| [`services/gateway/`](services/gateway/) | MCP interface, access control and private owner API. |
| [`services/mail/`](services/mail/) | Email ingestion, local processing, annotation and retrieval. |
| [`apps/dashboard/`](apps/dashboard/) | Owner-facing web interface served by Gateway. |
| [`tests/integration/`](tests/integration/) | Cross-service and browser integration tests. |
| [`compose.yaml`](compose.yaml) | Docker Compose configuration for the implemented services. |
| [`compose.serve.yaml`](compose.serve.yaml) | Private Tailscale access configuration. |

Service-specific setup instructions are in the [Gateway](services/gateway/README.md) and [Mail](services/mail/README.md) READMEs.

## Current sticking points

### Sensitivity detection

Detecting email addresses and names is relatively straightforward. Contextual information is harder: a sentence describing a medical diagnosis, financial difficulty or an application outcome can be sensitive even when it contains no conventional personally identifiable information.

Mail currently uses Presidio and a local Qwen model to identify sensitive passages. The owner controls access through 4 levels (0 to 3), with an additional never-disclose category for credentials and other access-granting information. The challenge is reliably identifying what should be protected before those rules are applied, without removing useful information unnecessarily.

Experiments with alternative models, prompts and classifiers have not yet met the required privacy and utility criteria on independent test data. The [sensitivity detection benchmark](https://github.com/Coshea46/ai-memory-system/pull/11) contains the experimental methods, results and failure analysis. It remains separate from the deployed implementation.

### Local inference performance

Running the email processing pipeline on a CPU-only Raspberry Pi 400 is expensive. The initial offline Pi benchmark took approximately 583 seconds to ingest and publish a single synthetic message with reasoning enabled on every Qwen pass. The current target is around 60 seconds per email, without compromising disclosure quality. See the [model setup and measurements](services/mail/MODELS.md#offline-pi-checks-and-measurements).

The next priority is to establish a reliable sensitivity detection approach, then benchmark the qualifying configurations on the Pi before integrating them. Once Mail is ready, the next major service is Chat Records.
