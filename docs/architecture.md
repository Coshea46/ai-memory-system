# AI Memory System

The system keeps chat records, saved memories and instructions on a Raspberry Pi so they can be used across AI assistants. The owner controls which sources each assistant can use and what it can see. The system can stop future disclosures; it cannot take back information an assistant has already received.

The implemented slice is the [private dashboard and Gateway](../services/gateway/README.md) with [Mail](services/mail/architecture.md). The other services below describe the target design. The dashboard discovers available services through its local registry. Each service owns its own setup and needs explicit grants.

## System overview

![AI assistants and the owner dashboard connect to Gateway, which routes requests to services on the Raspberry Pi](./diagram-images/system-architecture.svg)

<details>
<summary>Mermaid fallback</summary>

```mermaid
flowchart LR
    Assistant["AI assistants"]
    Owner["Owner's browser"]
    subgraph Pi["Raspberry Pi"]
        Gateway["Gateway"]
        Dashboard["Private dashboard"]
        Mail["Mail"]
        Uni["University Utilities"]
        Chat["Chat Records"]
        Calendar["Calendar (planned)"]
        Dashboard -->|"Owner-only admin API"| Gateway
        Gateway -->|"Private HTTP"| Mail
        Gateway -->|"Private HTTP"| Uni
        Gateway -->|"Private HTTP"| Chat
        Gateway -->|"Private HTTP"| Calendar
    end
    Owner -->|"Private HTTPS over Tailscale"| Dashboard
    Assistant -->|"MCP over HTTPS"| Gateway
    Mail -->|"HTTPS"| MailProviders["Gmail / Outlook"]
    Uni -->|"HTTPS"| UniProviders["EdStem / Learn*"]
    Calendar -->|"HTTPS"| CalProviders["Calendar providers"]
```

</details>

`*` Learn requires an approved integration. Calendar access is planned, not implemented.

## Service boundaries

| Component | Responsibility |
| --- | --- |
| Gateway | Authenticates assistant connections, exposes MCP tools and applies the owner's current access settings. |
| [Mail](services/mail/architecture.md) | Reads email, processes useful passages and summaries locally, and returns only the views a caller may see. |
| University Utilities | Owns university connectors and course data. The EdStem connector runs on the Pi; EdStem itself does not. |
| Chat Records | Keeps verbatim chats, saved memories, files and user-authored instructions. An extracted memory can point back to the original wording without replacing it. |
| Calendar | Owns actual calendar events and availability. An email notice is not proof something is booked. |

Backend services own their data. If a service needs a cache, it owns that cache; Gateway does not operate a shared result cache. Gateway uses their APIs rather than reading their databases. Mail and Calendar need no direct connection: Gateway can retrieve a notice from Mail, check the event in Calendar, and present a proposed change. Sending an email notice does not authorise a calendar write.

## Privacy controls

The owner opens the dashboard alongside their chat app. Gateway serves its assets and owner routes privately behind Tailscale Serve on a separate listener from MCP. The dashboard changes settings, but the Gateway enforces them even when the tab is closed.

Gateway identifies the authenticated assistant connection. It decides which sources and maximum tier that connection can use. Each backend owns its own taxonomy and decides what its data looks like at that tier. Tier 0 hides flagged material; levels 1–3 allow progressively more. The internal never-disclose class cannot be unlocked by any level.

Gateway checks current access again before sending a response. If access narrowed during the request, Gateway discards the broader result and requests a permitted view or withholds it. Reads are automatic by default. A connection can opt into [one-time approval](services/disclosure.md). Gateway records owner-only Activity at the final disclosure boundary. Retained responses are isolated from Mail search and purged when their sources are forgotten. If a service is uncertain, it returns less rather than asking the owner to clear a review queue.

## Repo structure

- `services/` contains the independently built backends, with source, tests and a Dockerfile per service.
- `apps/dashboard/` contains the browser UI. Gateway can serve its built assets on the private admin interface; it does not need a separate container.
- `tests/integration/` covers behaviour across service boundaries.
- `compose.yaml` describes how the system runs together.
