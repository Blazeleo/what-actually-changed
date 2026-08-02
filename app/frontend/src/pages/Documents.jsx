import { useEffect, useState } from "react";
import { documentRawUrl, getDocumentText, getRegister, listDocuments } from "../api.js";

function DocList({ title, docs, selected, onSelect }) {
  if (docs.length === 0) return null;
  return (
    <div className="doc-list">
      <h3>{title}</h3>
      <ul>
        {docs.map((d) => (
          <li key={d.path}>
            <button
              className={selected === d.path ? "doc-list__item doc-list__item--active" : "doc-list__item"}
              onClick={() => onSelect(d)}
            >
              {d.label}
              <span className="doc-kind">{d.kind}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function RegisterTable({ funds }) {
  if (!funds?.length) return null;
  return (
    <>
      <h2>Index register</h2>
      <p className="page-intro">
        The firm's tracked funds — the source of truth the applicability screen checks a
        provider notice's stated scope against.
      </p>
      <table className="register-table">
        <thead>
          <tr>
            <th>Fund</th>
            <th>Tracked index</th>
            <th>ISIN</th>
            <th>AUM</th>
            <th>Inception</th>
          </tr>
        </thead>
        <tbody>
          {funds.map((f) => (
            <tr key={f.fund}>
              <td>{f.fund}</td>
              <td>{f.index}</td>
              <td>{f.isin}</td>
              <td>{f.aum}</td>
              <td>{f.inception}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

export default function Documents() {
  const [documents, setDocuments] = useState({ provider_docs: [], internal_ops: [] });
  const [register, setRegister] = useState([]);
  const [loadError, setLoadError] = useState(null);
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [textContent, setTextContent] = useState(null);
  const [previewError, setPreviewError] = useState(null);

  useEffect(() => {
    listDocuments()
      .then(setDocuments)
      .catch((err) => setLoadError(String(err)));
    getRegister()
      .then((r) => setRegister(r.funds))
      .catch(() => {});
  }, []);

  async function handleSelect(doc) {
    setSelectedDoc(doc);
    setTextContent(null);
    setPreviewError(null);
    if (doc.kind !== "pdf") {
      try {
        const { text } = await getDocumentText(doc.path);
        setTextContent(text);
      } catch (err) {
        setPreviewError(String(err));
      }
    }
  }

  const noDocuments =
    !loadError && documents.provider_docs.length === 0 && documents.internal_ops.length === 0;

  return (
    <div className="page page--documents">
      <h1>Documents</h1>

      <RegisterTable funds={register} />

      {loadError && (
        <div className="banner banner--error">
          {loadError}
          <br />
          <span className="muted">
            The backend isn't running. Start it, then reload this page.
            <br />
            <code>uvicorn index_copilot.webapp.app:app --port 8000</code>
          </span>
        </div>
      )}

      {noDocuments && (
        <div className="banner banner--neutral">
          No documents found under <code>corpus/provider_docs/</code> or{" "}
          <code>corpus/internal_ops/</code>.
        </div>
      )}

      {!loadError && !noDocuments && (
        <div className="documents-layout">
          <div className="documents-sidebar">
            <DocList
              title="Provider documents"
              docs={documents.provider_docs}
              selected={selectedDoc?.path}
              onSelect={handleSelect}
            />
            <DocList
              title="Internal SOPs"
              docs={documents.internal_ops}
              selected={selectedDoc?.path}
              onSelect={handleSelect}
            />
          </div>
          <div className="documents-preview">
            {!selectedDoc && <p className="muted">Select a document to preview it.</p>}
            {previewError && <div className="banner banner--error">{previewError}</div>}
            {selectedDoc && selectedDoc.kind === "pdf" && (
              <iframe title={selectedDoc.label} src={documentRawUrl(selectedDoc.path)} className="pdf-frame" />
            )}
            {selectedDoc && selectedDoc.kind !== "pdf" && !previewError && textContent !== null && (
              <pre className="text-preview">{textContent}</pre>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
