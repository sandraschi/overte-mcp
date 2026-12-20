export type StepState = "done" | "todo" | "unknown";

export interface ChecklistInputs {
  /** undefined = still loading / no data; true/false = real answer. */
  domainReachable?: boolean;
  /** `connected` from GET /api/overte/bridge; undefined while unknown. */
  bridgeConnected?: boolean;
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
 * The backend reports no "bridge installed" field, only `connected`. A connected
 * bridge is necessarily installed (or loaded by hand); otherwise installation
 * is unknown, never claimed absent.
 */
export function deriveSteps(i: ChecklistInputs): ChecklistSteps {
  return {
    domain: flag(i.domainReachable),
    installed: i.bridgeConnected ? "done" : "unknown",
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
