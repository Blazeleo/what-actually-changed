import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { createRun, getRun, streamRun, submitDecision } from "./api.js";

// Shared run state so the stage pages (Overview / Watcher / Applicability /
// Impact / Memo) can each read the same run without re-deriving it or
// losing it on navigation - a live SSE run accumulates into this context as
// it streams, and a historical run loaded from GET /api/runs/{id} (via
// History, or via the runId this module persists to localStorage so a
// reload of e.g. /run/applicability doesn't lose the run) populates the
// exact same shape. Stage pages don't need to know which source they got.

const RunContext = createContext(null);

const STORAGE_KEY = "index-copilot:last-run-id";

const NODE_ORDER = ["watcher", "applicability_screen", "impact_mapper", "memo_drafter", "analyst_signoff"];

const EMPTY_RUN = {
  runId: null,
  documentLabel: null,
  priorDocumentLabel: null,
  memoVariant: null,
  statuses: {},
  pendingMemo: null,
  finalDecision: null,
  isLive: false,
  loading: false,
  error: null,
};

function fromHistoryEntry(entry) {
  const statuses = {};
  if (entry.diff_result) statuses.watcher = { status: "done", state: entry.diff_result };
  if (entry.applicability_result) statuses.applicability_screen = { status: "done", state: entry.applicability_result };
  if (entry.impact_result) statuses.impact_mapper = { status: "done", state: entry.impact_result };
  if (entry.memo) statuses.memo_drafter = { status: "done", state: entry.memo };
  if (entry.decision) statuses.analyst_signoff = { status: "done", state: { decision: entry.decision } };

  return {
    runId: entry.run_id,
    documentLabel: entry.document_label,
    priorDocumentLabel: entry.prior_document_label,
    memoVariant: entry.memo_variant,
    statuses,
    pendingMemo: null,
    finalDecision: entry.decision || null,
    isLive: false,
    loading: false,
    error: null,
  };
}

// Lazy initial state: if a run id was persisted from a previous session,
// start already in a loading state on the very first render - not after an
// effect fires. Stage pages redirect to "/" synchronously when there's no
// runId, so without this the redirect wins the race against the async
// hydration fetch every time, bouncing a reload of e.g. /run/applicability
// to the overview page before the fetch can even resolve.
function initialRun() {
  const savedId = localStorage.getItem(STORAGE_KEY);
  return savedId ? { ...EMPTY_RUN, runId: savedId, loading: true } : EMPTY_RUN;
}

export function RunProvider({ children }) {
  const [run, setRun] = useState(initialRun);
  const sourceRef = useRef(null);
  const hydratedRef = useRef(false);

  const loadRun = useCallback(async (runId, { silent = false } = {}) => {
    sourceRef.current?.close();
    setRun((r) => ({ ...EMPTY_RUN, runId, loading: true }));
    try {
      const entry = await getRun(runId);
      setRun(fromHistoryEntry(entry));
      localStorage.setItem(STORAGE_KEY, runId);
    } catch (err) {
      // A run that's still running or awaiting sign-off has no REST
      // endpoint yet (see webapp/app.py - only decided runs are written to
      // history), so a reload during that window can't recover it: that's
      // an expected, documented gap, not a failure worth alarming over.
      // Clear the stale id so it doesn't keep re-failing on every future
      // load, and only surface an error when this wasn't a silent
      // best-effort hydration (e.g. an explicit "open in run view" click).
      localStorage.removeItem(STORAGE_KEY);
      setRun((r) => ({ ...EMPTY_RUN, loading: false, error: silent ? null : String(err) }));
    }
  }, []);

  // On first mount, try to re-hydrate whatever run was last open so a
  // reload of a stage URL (e.g. /run/applicability) doesn't land empty.
  // Only works for completed (decided) runs - a run still awaiting sign-off
  // has no REST endpoint - so this silently no-ops for those rather than
  // surfacing a scary error for what is a documented, expected gap.
  useEffect(() => {
    if (hydratedRef.current) return;
    hydratedRef.current = true;
    const savedId = localStorage.getItem(STORAGE_KEY);
    if (savedId) loadRun(savedId, { silent: true });
    return () => sourceRef.current?.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function markNext(currentKey, statuses) {
    const idx = NODE_ORDER.indexOf(currentKey);
    const nextKey = NODE_ORDER[idx + 1];
    if (!nextKey || statuses[nextKey]) return {};
    return { [nextKey]: { status: "running" } };
  }

  const startRun = useCallback(async ({ documentPath, documentLabel, priorDocumentPath, priorDocumentLabel, memoVariant }) => {
    sourceRef.current?.close();

    setRun({
      ...EMPTY_RUN,
      documentLabel,
      priorDocumentLabel,
      memoVariant,
      statuses: { watcher: { status: "running" } },
      isLive: true,
      loading: true,
    });

    try {
      const { run_id } = await createRun({
        document_path: documentPath,
        prior_document_path: priorDocumentPath || null,
        applicability_variant: null,
        memo_variant: memoVariant || null,
      });
      localStorage.setItem(STORAGE_KEY, run_id);
      setRun((r) => ({ ...r, runId: run_id }));

      sourceRef.current = streamRun(run_id, {
        onNode: ({ node, state }) => {
          setRun((r) => {
            const statuses = { ...r.statuses, [node]: { status: "done", state }, ...markNext(node, r.statuses) };
            return { ...r, statuses };
          });
        },
        onInterrupt: ({ memo }) => {
          setRun((r) => ({
            ...r,
            statuses: { ...r.statuses, analyst_signoff: { status: "awaiting" } },
            pendingMemo: memo,
            loading: false,
          }));
        },
        onError: () => {
          setRun((r) => ({
            ...r,
            error: "Lost connection to this run. It may still be finishing — reload to check.",
            loading: false,
          }));
        },
      });
    } catch (err) {
      setRun((r) => ({ ...r, error: String(err), loading: false }));
    }
  }, []);

  const decide = useCallback(async (decision) => {
    setRun((r) => ({ ...r, loading: true }));
    try {
      await submitDecision(run.runId, decision);
      setRun((r) => ({
        ...r,
        statuses: { ...r.statuses, analyst_signoff: { status: "done", state: { decision } } },
        finalDecision: decision,
        pendingMemo: null,
        loading: false,
      }));
    } catch (err) {
      setRun((r) => ({ ...r, error: String(err), loading: false }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run.runId]);

  const reset = useCallback(() => {
    sourceRef.current?.close();
    localStorage.removeItem(STORAGE_KEY);
    setRun(EMPTY_RUN);
  }, []);

  return (
    <RunContext.Provider value={{ run, startRun, decide, loadRun, reset }}>
      {children}
    </RunContext.Provider>
  );
}

export function useRun() {
  const ctx = useContext(RunContext);
  if (!ctx) throw new Error("useRun must be used within a RunProvider");
  return ctx;
}
