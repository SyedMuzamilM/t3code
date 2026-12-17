# Local diagnostics and privacy in this fork

This build does not send product analytics, automatic feedback, crash reports or connection traces to T3. The server has no analytics queue, delivery timer, ingest endpoint or install-ID generator. Clients do not add account or device tracking IDs to WebSocket URLs. The server ignores tracking IDs sent by older clients.

## Upgrading

- Rebuild **both** the server and clients from this fork. An upstream server, hosted app, or previous binary still follows its own policies.
- Existing telemetry preferences, managed settings and environment variables such as `T3CODE_TELEMETRY_ENABLED=true` cannot turn reporting back on. The server treats agent feedback as off. Old IDs, reports and preferences already stored on disk are not automatically deleted.
- Desktop and server OTLP exports for traces, logs and metrics are disabled even when a collector is saved, configured in the environment, or passed through desktop startup. The export controls are removed and this server declines collector tests. Browser spans are not uploaded to the environment.
- Build a new native mobile app to remove Expo Observe. A JavaScript-only update cannot remove a native crash reporter. This fork disables upstream Expo over-the-air updates; install a new build to upgrade.

## What still works

Local logs, diagnostic views, usage counters and resource monitoring remain available on the machine running the environment. An authorized remote client can access diagnostics on its connected server. These files and views can contain sensitive information; review them before sharing.

This is not an offline mode. Authentication, update and model checks, providers, connected environments and other integrations make functional requests. For example, sign-in can identify a device in your session list, and [mobile notifications](./mobile-notifications.md) can send activity details to a configured relay when enabled. Provider CLIs, external services and separately deployed relay infrastructure have their own data policies.
