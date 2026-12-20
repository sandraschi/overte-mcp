import { ApiError } from "./map-api";

export type StepState = "done" | "todo" | "unknown";

export interface ChecklistInputs {
  /** undefined = still loading / no data; true/false = real answer. */
  domainReachable?: boolean;
  /** `connected` from GET /api/overte/bridge; undefined while unknown. */
  bridgeConnected?: boolean;
  /**
   * `installed` from GET /api/overte/bridge: true/false = registered as a domain
   * persistent script or not; null = the backend could not read the domain admin API;
   * undefined = still loading, or an older backend without the field.
   */
  bridgeInstalled?: boolean | null;
  /** `count` from POST /api/overte/nearby; undefined while unknown or bridge down. */
  entityCount?: number;
}

export interface ChecklistSteps {
  domain: StepState;
  installed: StepState;
  connected: StepState;
  entity: StepState;
}

const flag = (v: boolean | undefined): StepState =>
  v === undefined ? "unknown" : v ? "done" : "todo";

/**
 * Bridge installed: the backend's `installed` flag when it gives one. Without it (null or
 * absent) a connected bridge is necessarily installed (or loaded by hand); otherwise
 * installation is unknown, never claimed absent.
 */
export function deriveSteps(i: ChecklistInputs): ChecklistSteps {
  return {
    domain: flag(i.domainReachable),
    installed:
      typeof i.bridgeInstalled === "boolean"
        ? flag(i.bridgeInstalled)
        : i.bridgeConnected
          ? "done"
          : "unknown",
    connected: flag(i.bridgeConnected),
    entity:
      i.bridgeConnected === false
        ? "todo"
        : i.entityCount === undefined
          ? "unknown"
          : i.entityCount > 0
            ? "done"
            : "todo",
  };
}

export const allDone = (s: ChecklistSteps): boolean => Object.values(s).every((v) => v === "done");

/**
 * Why /api/overte/status failed. An HTTP error (e.g. 502 domain_unreachable) came from the
 * overte-mcp backend, so it is the domain that did not answer; anything else (network error,
 * refused connection) means the backend itself is not reachable.
 */
export function domainProblem(err: unknown): "domain" | "backend" | null {
  if (!err) return null;
  return err instanceof ApiError ? "domain" : "backend";
}
