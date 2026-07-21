const BASE = "/api";

export async function listDocuments() {
  const res = await fetch(`${BASE}/documents`);
  return res.json();
}

export async function getDocumentText(path) {
  const res = await fetch(`${BASE}/documents/text?path=${encodeURIComponent(path)}`);
  return res.json();
}

export function documentRawUrl(path) {
  return `${BASE}/documents/raw?path=${encodeURIComponent(path)}`;
}

export async function createRun(payload) {
  const res = await fetch(`${BASE}/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`create_run failed: ${res.status}`);
  return res.json();
}

/**
 * Opens an EventSource against the run's stream and dispatches to the
 * given handlers. Returns the EventSource so the caller can close() it.
 */
export function streamRun(runId, { onNode, onInterrupt, onError }) {
  const source = new EventSource(`${BASE}/runs/${runId}/stream`);
  source.addEventListener("node", (e) => onNode?.(JSON.parse(e.data)));
  source.addEventListener("interrupt", (e) => {
    onInterrupt?.(JSON.parse(e.data));
    source.close();
  });
  source.addEventListener("error", (e) => {
    onError?.(e);
  });
  return source;
}

export async function submitDecision(runId, decision) {
  const res = await fetch(`${BASE}/runs/${runId}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision }),
  });
  if (!res.ok) throw new Error(`decision failed: ${res.status}`);
  return res.json();
}

export async function listRuns() {
  const res = await fetch(`${BASE}/runs`);
  return res.json();
}

export async function getRun(runId) {
  const res = await fetch(`${BASE}/runs/${runId}`);
  return res.json();
}
