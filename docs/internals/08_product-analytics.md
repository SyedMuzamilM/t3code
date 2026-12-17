# Product analytics in this fork

Production keeps the analytics interface for compatibility but binds it to a [no-op service](../../apps/server/src/telemetry/AnalyticsService.ts). Returning false prevents callers from marking reports as delivered. The provider analytics ledger and delegated-task subscriber are not installed at startup.

Desktop and server use the shared local-only diagnostic policy. Product events, relay trace export, browser trace uploads, mobile crash reporting and diagnostic exports must remain disabled regardless of build variables, saved preferences or shell discovery. Keep functional authentication, transport and local diagnostics independent of these paths.

See [Local diagnostics and privacy](../user/telemetry.md) for upgrade notes and scope.
