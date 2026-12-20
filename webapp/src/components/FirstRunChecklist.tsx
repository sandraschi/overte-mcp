import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, CircleDashed, ListChecks, X } from "lucide-react";
import { type ReactNode, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { allDone, deriveSteps, domainProblem, type StepState } from "../lib/checklist";
import { ApiError, mapApi } from "../lib/map-api";

export const DISMISS_KEY = "overte-mcp.checklist.dismissed";

interface BridgeStatus {
  connected: boolean;
  /** Absent on backends older than 0.4.0; null when the domain admin API is unreadable. */
  installed?: boolean | null;
}

const MARK: Record<StepState, { glyph: ReactNode; cls: string; label: string }> = {
  done: { glyph: <Check className="w-4 h-4" />, cls: "text-emerald-400", label: "done" },
  todo: { glyph: <X className="w-4 h-4" />, cls: "text-red-400", label: "not yet" },
  unknown: {
    glyph: <CircleDashed className="w-4 h-4" />,
    cls: "text-slate-400",
    label: "unknown",
  },
};

const linkCls = "text-amber-500 hover:text-amber-400 font-bold underline";
const btnCls =
  "rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-xs font-bold text-amber-400 hover:bg-amber-500/20 disabled:opacity-40";

function Step(props: { n: number; state: StepState; title: string; children?: ReactNode }) {
  const m = MARK[props.state];
  return (
    <li
      className="flex items-start gap-3 text-sm"
      data-testid={`checklist-step-${props.n}`}
      data-state={props.state}
    >
      <span className={`mt-0.5 shrink-0 ${m.cls}`} role="img" aria-label={m.label}>
        {m.glyph}
      </span>
      <div className="space-y-1">
        <div className="font-bold text-white">{props.title}</div>
        <div className="text-slate-300">{props.children}</div>
      </div>
    </li>
  );
}

export function FirstRunChecklist({ host, port }: { host: string; port: number }) {
  const qc = useQueryClient();
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(DISMISS_KEY) === "1");
  const [forced, setForced] = useState(false);
  const settledOnce = useRef(false);

  const domain = useQuery({
    queryKey: ["checklist", "domain", host, port],
    queryFn: () =>
      mapApi<{ domain?: { nodes?: unknown[] } }>(
        `/api/overte/status?host=${encodeURIComponent(host)}&port=${port}`,
      ),
    retry: false,
    refetchInterval: 10000,
  });
  const bridge = useQuery({
    queryKey: ["checklist", "bridge"],
    queryFn: () => mapApi<BridgeStatus>("/api/overte/bridge"),
    retry: false,
    refetchInterval: 5000,
  });
  const connected = bridge.data?.connected;
  const nearby = useQuery({
    queryKey: ["checklist", "nearby"],
    queryFn: () =>
      mapApi<{ count: number }>("/api/overte/nearby", { position: [0, 0, 0], radius: 500 }),
    enabled: connected === true,
    retry: false,
    refetchInterval: 10000,
  });
  const install = useMutation({
    mutationFn: () => mapApi<{ changed?: boolean }>("/api/overte/bridge/install", {}),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["checklist", "bridge"] }),
  });

  const steps = deriveSteps({
    domainReachable: domain.data
      ? (domain.data.domain?.nodes?.length ?? 0) > 0
      : domain.error
        ? false
        : undefined,
    bridgeConnected: connected,
    bridgeInstalled: bridge.data?.installed,
    entityCount: nearby.data?.count,
  });

  // No flash: decide nothing until the first status and bridge answers (or errors) are in,
  // and, with a connected bridge, the first entity count (else step 4 reads "unknown" for
  // a moment and an all-green setup flashes the checklist). Only the first settle counts:
  // a later pending query (bridge connects, host changes) must not blank the panel or link.
  const pending = domain.isPending || bridge.isPending || (connected === true && nearby.isPending);
  if (!pending) settledOnce.current = true;
  if (!settledOnce.current) return null;

  const show = forced || (!dismissed && !allDone(steps));
  if (!show) {
    return (
      <button
        type="button"
        data-testid="show-checklist"
        className="text-xs text-amber-500 hover:text-amber-400 underline"
        onClick={() => {
          localStorage.removeItem(DISMISS_KEY);
          setDismissed(false);
          setForced(true);
        }}
      >
        Show setup checklist
      </button>
    );
  }

  const dismiss = () => {
    localStorage.setItem(DISMISS_KEY, "1");
    setDismissed(true);
    setForced(false);
  };
  const problem = domainProblem(domain.error);
  const installErr = install.error
    ? install.error instanceof ApiError || install.error instanceof Error
      ? install.error.message
      : "Install failed"
    : null;

  return (
    <section
      className="glass-panel border border-amber-500/20 space-y-4"
      style={{ padding: "16px 20px" }}
      data-testid="first-run-checklist"
    >
      <div className="flex items-center justify-between gap-3">
        <h3 className="flex items-center gap-2 text-sm font-bold uppercase tracking-widest text-amber-500">
          <ListChecks className="w-4 h-4" /> First-run setup
        </h3>
        <button
          type="button"
          data-testid="checklist-dismiss"
          onClick={dismiss}
          className="text-xs text-slate-400 hover:text-white"
        >
          Dismiss
        </button>
      </div>
      <ol className="space-y-3">
        <Step n={1} state={steps.domain} title="Domain reachable">
          {steps.domain === "done" ? (
            "Domain server is answering."
          ) : (
            <>
              {problem === "backend"
                ? "overte-mcp backend not reachable. "
                : problem === "domain" || steps.domain === "todo"
                  ? "No domain server answered. "
                  : "Checking… "}
              <Link to="/help#get-overte" className={linkCls}>
                Help → Get Overte
              </Link>
            </>
          )}
        </Step>
        <Step n={2} state={steps.installed} title="Bridge installed">
          {steps.installed === "done" ? (
            bridge.data?.installed === true ? (
              "Bridge is registered as a domain persistent script."
            ) : (
              "Bridge is running, so it is installed."
            )
          ) : (
            <span className="flex flex-wrap items-center gap-2">
              {steps.installed === "todo"
                ? "Bridge is not registered on the domain."
                : "Install status is not reported until the bridge connects."}
              <button
                type="button"
                data-testid="checklist-install"
                className={btnCls}
                disabled={install.isPending}
                onClick={() => install.mutate()}
              >
                {install.isPending ? "Installing…" : "Install bridge"}
              </button>
              {install.isSuccess && (
                <span className="text-emerald-400">
                  {install.data.changed ? "Registered — domain restarting." : "Already registered."}
                </span>
              )}
              {installErr && <span className="text-red-400">{installErr}</span>}
            </span>
          )}
        </Step>
        <Step n={3} state={steps.connected} title="Bridge connected">
          {steps.connected === "done" ? (
            "Bridge is connected."
          ) : (
            <>
              {steps.connected === "unknown"
                ? "Checking…"
                : "waiting for the assignment-client agent…"}{" "}
              <Link to="/help" className={linkCls}>
                Help
              </Link>
            </>
          )}
        </Step>
        <Step n={4} state={steps.entity} title="First entity">
          <span className="flex flex-wrap items-center gap-2">
            {steps.entity === "done"
              ? "Entities found in the world."
              : steps.connected !== "done"
                ? "Needs a connected bridge."
                : steps.entity === "todo"
                  ? "The world is empty."
                  : "Checking…"}
            <Link to="/map" className={btnCls}>
              Open World Map
            </Link>
          </span>
        </Step>
      </ol>
    </section>
  );
}
