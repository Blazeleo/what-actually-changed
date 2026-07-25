const BASE = "/api";

const BACKEND_HINT = 'is "uvicorn index_copilot.webapp.app:app" running on :8000?';

// In dev, Vite proxies /api/* to :8000 (see vite.config.js). If the backend
// process itself is down, the proxy is still up and answers with a real
// HTTP error (502/503/504) rather than the browser's fetch() throwing a
// network error - so both cases need to read as "backend unreachable",
// not just a raw status code nobody but a developer would parse.
function unreachableMessage(detail) {
  return `Can't reach the backend — ${BACKEND_HINT} (${detail})`;
}

async function request(path, options) {
  let res;
  try {
    res = await fetch(path, options);
  } catch (err) {
    throw new Error(unreachableMessage(err.message));
  }
  if ([502, 503, 504].includes(res.status)) {
    throw new Error(unreachableMessage(`proxy got HTTP ${res.status} from the backend`));
  }
  if (!res.ok) {
    throw new Error(`${path} returned ${res.status}`);
  }
  return res.json();
}

function getJSON(path) {
  return request(path);
}

function postJSON(path, body) {
  return request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function listDocuments() {
  return getJSON(`${BASE}/documents`);
}

export async function getConfig() {
  return getJSON(`${BASE}/config`);
}

export async function getDocumentText(path) {
  return getJSON(`${BASE}/documents/text?path=${encodeURIComponent(path)}`);
}

export function documentRawUrl(path) {
  return `${BASE}/documents/raw?path=${encodeURIComponent(path)}`;
}

export async function retrieveCorpus(query, topK = 4) {
  return getJSON(`${BASE}/retrieve?query=${encodeURIComponent(query)}&top_k=${topK}`);
}

export async function createRun(payload) {
  return postJSON(`${BASE}/runs`, payload);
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
  return postJSON(`${BASE}/runs/${runId}/decision`, { decision });
}

export async function listRuns() {
  return getJSON(`${BASE}/runs`);
}

export async function getRun(runId) {
  return getJSON(`${BASE}/runs/${runId}`);
}
