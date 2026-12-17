import * as Context from "effect/Context";
import * as Effect from "effect/Effect";
import { constant } from "effect/Function";
import * as Layer from "effect/Layer";

/**
 * Compatibility boundary for existing feature call sites, including agent feedback.
 * No HTTP client, host identity, event queue, retry timer, or shutdown work.
 * Returning false matters: callers must never mark a report as sent.
 */
export class AnalyticsService extends Context.Service<
  AnalyticsService,
  {
    readonly record: (
      event: string,
      properties?: Readonly<Record<string, unknown>>,
      options?: { readonly anonymous?: boolean },
    ) => Effect.Effect<boolean>;
    readonly flush: Effect.Effect<void>;
  }
>()("t3/telemetry/AnalyticsService") {}

export const layer = Layer.succeed(AnalyticsService, {
  record: constant(Effect.succeed(false)),
  flush: Effect.void,
});
