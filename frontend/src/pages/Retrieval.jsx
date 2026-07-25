import { useState } from "react";
import { retrieveCorpus } from "../api.js";

// Concrete starting points so an analyst isn't staring at an empty box -
// these map to real content in the SOP corpus and the glossary.
const EXAMPLES = [
  "minimum free float requirement",
  "quarterly review basket update",
  "nationality reassignment",
  "fast entry IPO threshold",
];

function Hit({ hit }) {
  const isGlossary = hit.kind === "glossary";
  return (
    <li className="retrieval-hit">
      <div className="retrieval-hit__head">
        <span className={`retrieval-source retrieval-source--${isGlossary ? "glossary" : "sop"}`}>
          {hit.document} · {hit.locator}
        </span>
        <span className="retrieval-dist" title="cosine distance — lower is closer">
          {hit.distance.toFixed(4)}
        </span>
      </div>
      <p className="retrieval-hit__text">{hit.text}</p>
    </li>
  );
}

export default function Retrieval() {
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(4);
  const [results, setResults] = useState(null);
  const [lastQuery, setLastQuery] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function runSearch(term) {
    const q = (term ?? query).trim();
    if (!q) return;
    setBusy(true);
    setError(null);
    try {
      const data = await retrieveCorpus(q, topK);
      setResults(data.results);
      setLastQuery(data.query);
    } catch (err) {
      setError(String(err));
      setResults(null);
    } finally {
      setBusy(false);
    }
  }

  function handleSubmit(e) {
    e.preventDefault();
    runSearch();
  }

  function handleExample(term) {
    setQuery(term);
    runSearch(term);
  }

  const sops = results?.filter((r) => r.kind === "sop") ?? [];
  const glossary = results?.filter((r) => r.kind === "glossary") ?? [];

  return (
    <div className="page">
      <h1>Retrieval</h1>
      <p className="page-intro">
        Search the internal SOP corpus and methodology glossary directly — the same
        similarity search the impact mapper runs, on its own so you can explore what the
        corpus holds without starting a full run. Results are ranked by embedding distance
        (lower is closer). This is <strong>raw retrieval</strong>: a hit means “semantically
        nearest”, not “confirmed to govern a change” — that judgment is the pipeline’s
        relevance gate, not this.
      </p>

      <form className="retrieval-form" onSubmit={handleSubmit}>
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="e.g. minimum free float requirement"
          aria-label="Search query"
        />
        <select value={topK} onChange={(e) => setTopK(Number(e.target.value))} aria-label="Results per corpus">
          {[3, 4, 5, 8].map((n) => (
            <option key={n} value={n}>
              Top {n} each
            </option>
          ))}
        </select>
        <button type="submit" disabled={busy || !query.trim()}>
          {busy ? "Searching…" : "Search"}
        </button>
      </form>

      <div className="retrieval-examples">
        <span className="muted">Try:</span>
        {EXAMPLES.map((ex) => (
          <button key={ex} type="button" className="retrieval-chip" onClick={() => handleExample(ex)}>
            {ex}
          </button>
        ))}
      </div>

      {error && <div className="banner banner--error">{error}</div>}

      {results && !error && (
        <div className="retrieval-results">
          <p className="muted retrieval-meta">
            {results.length} result{results.length === 1 ? "" : "s"} for “{lastQuery}”.
          </p>

          {results.length === 0 && <p className="muted">No matches in the corpus for that query.</p>}

          {sops.length > 0 && (
            <section className="retrieval-group">
              <h3 className="retrieval-group__title">
                Internal ops corpus <span className="muted">— SOPs, index register, ops calendar</span>
              </h3>
              <ul>
                {sops.map((h, i) => (
                  <Hit key={`sop-${i}`} hit={h} />
                ))}
              </ul>
            </section>
          )}

          {glossary.length > 0 && (
            <section className="retrieval-group">
              <h3 className="retrieval-group__title">
                Methodology glossary <span className="muted">— definitions, not SOP coverage</span>
              </h3>
              <ul>
                {glossary.map((h, i) => (
                  <Hit key={`gloss-${i}`} hit={h} />
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
