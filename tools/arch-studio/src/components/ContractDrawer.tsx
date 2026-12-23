import { useEffect, useRef, useState } from "react";
import { Check, Copy, FileJson, X } from "lucide-react";
import type { ArchNode, ExampleResponse } from "../types/graph";

interface ContractDrawerProps {
  contractNode: ArchNode | null;
  example: ExampleResponse | null;
  loading: boolean;
  error: string | null;
  mentorMode: boolean;
  onClose: () => void;
  onRetry: () => void;
}

export function ContractDrawer({
  contractNode,
  example,
  loading,
  error,
  mentorMode,
  onClose,
  onRetry,
}: ContractDrawerProps) {
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!contractNode) return;
    closeBtnRef.current?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [contractNode, onClose]);

  if (!contractNode) return null;

  const formattedJson = example ? JSON.stringify(example.content, null, 2) : "";

  const handleCopy = async () => {
    if (!formattedJson) return;
    try {
      await navigator.clipboard.writeText(formattedJson);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div
      className="drawer-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside
        className="contract-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="contract-drawer-title"
      >
        <div className="drawer-header">
          <div className="drawer-title-group">
            <FileJson size={18} aria-hidden="true" />
            <div>
              <h2 id="contract-drawer-title">{contractNode.title}</h2>
              <p className="drawer-subtitle">
                {contractNode.id} · Owner: {contractNode.owner} · Zone:{" "}
                {contractNode.trust_zone}
              </p>
            </div>
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Đóng ngăn xem hợp đồng JSON"
          >
            <X size={18} />
          </button>
        </div>

        <div className="drawer-body">
          <p className="drawer-summary">{contractNode.summary}</p>

          {contractNode.security_invariants.length > 0 && (
            <section className="drawer-section">
              <h3>Ràng buộc bảo mật (Security Invariants)</h3>
              <ul className="invariant-list">
                {contractNode.security_invariants.map((inv) => (
                  <li key={inv}>{inv}</li>
                ))}
              </ul>
            </section>
          )}

          {!mentorMode && contractNode.schema_sha256 && (
            <section className="drawer-section">
              <h3>Schema SHA-256</h3>
              <code className="sha-code">{contractNode.schema_sha256}</code>
            </section>
          )}

          <section className="drawer-section">
            <div className="section-row">
              <h3>
                Ví dụ JSON mẫu{" "}
                {example ? <span className="mono">({example.filename})</span> : null}
              </h3>
              {formattedJson && (
                <button
                  type="button"
                  className="btn-secondary btn-sm"
                  onClick={handleCopy}
                >
                  {copied ? <Check size={14} /> : <Copy size={14} />}
                  <span>{copied ? "Đã sao chép" : "Copy JSON"}</span>
                </button>
              )}
            </div>

            {loading && (
              <div className="state-box" role="status">
                Đang tải tệp ví dụ từ <code>/api/example</code>...
              </div>
            )}

            {error && (
              <div className="error-box" role="alert">
                <p>{error}</p>
                <button type="button" className="btn-secondary btn-sm" onClick={onRetry}>
                  Thử tải lại
                </button>
              </div>
            )}

            {!loading && !error && formattedJson && (
              <pre className="json-preview">
                <code>{formattedJson}</code>
              </pre>
            )}
          </section>
        </div>
      </aside>
    </div>
  );
}
