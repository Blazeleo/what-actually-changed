import { useEffect, useState } from "react";
import { documentRawUrl, getDocumentText, listDocuments } from "../api.js";

function DocList({ title, docs, selected, onSelect }) {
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

export default function Documents() {
  const [documents, setDocuments] = useState({ provider_docs: [], internal_ops: [] });
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [textContent, setTextContent] = useState(null);

  useEffect(() => {
    listDocuments().then(setDocuments);
  }, []);

  async function handleSelect(doc) {
    setSelectedDoc(doc);
    setTextContent(null);
    if (doc.kind !== "pdf") {
      const { text } = await getDocumentText(doc.path);
      setTextContent(text);
    }
  }

  return (
    <div className="page page--documents">
      <h1>Documents</h1>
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
          {selectedDoc && selectedDoc.kind === "pdf" && (
            <iframe title={selectedDoc.label} src={documentRawUrl(selectedDoc.path)} className="pdf-frame" />
          )}
          {selectedDoc && selectedDoc.kind !== "pdf" && textContent !== null && (
            <pre className="text-preview">{textContent}</pre>
          )}
        </div>
      </div>
    </div>
  );
}
