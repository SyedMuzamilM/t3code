import { assert, it } from "@effect/vitest";
import * as ConfigProvider from "effect/ConfigProvider";
import * as Effect from "effect/Effect";

import * as Analytics from "./AnalyticsService.ts";

it.effect("refuses product events and anonymous feedback even with legacy opt-ins", () =>
  Effect.gen(function* () {
    const analytics = yield* Analytics.AnalyticsService;
    assert.isFalse(yield* analytics.record("server.boot.heartbeat"));
    assert.isFalse(yield* analytics.record("agent.feedback", {}, { anonymous: true }));
    yield* analytics.flush;
  }).pipe(
    // The real service must build without HTTP, filesystem, secrets, or randomness.
    Effect.provide([
      Analytics.layer,
      ConfigProvider.layer(
        ConfigProvider.fromEnvRecord({
          T3CODE_TELEMETRY_ENABLED: "true",
          T3CODE_TELEMETRY_HOST: "https://ingest.example.test",
          T3CODE_TELEMETRY_FLUSH_BATCH_SIZE: "1",
        }),
      ),
    ]),
  ),
);
