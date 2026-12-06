/**
 * PhotoBG-Web Integration Route Stub (LOCKED until owner integration approval).
 * Target location after approval: PhotoBG-Web/app/ledger/page.tsx
 * Reuses PhotoBG navigation & blue theme without modifying existing PhotoBG tools.
 */
import React from "react";

export interface SmartLedgerAdapterProps {
  localPort?: number;
}

export default function SmartCustomerLedgerPage({ localPort = 48120 }: SmartLedgerAdapterProps) {
  const ledgerUrl = `http://127.0.0.1:${localPort}/`;
  return (
    <main style={{ minHeight: "100vh", background: "#f1f5f9", padding: "16px" }}>
      <div style={{ maxWidth: 1360, margin: "0 auto", background: "#fff", borderRadius: 12, border: "1px solid #cbd5e1", overflow: "hidden" }}>
        <header style={{ background: "#0b3d91", color: "#fff", padding: "12px 18px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <strong>PhotoBG — Smart Customer Ledger</strong>
          <a href="/studio" style={{ color: "#dbeafe", textDecoration: "none", fontWeight: 700 }}>Back to PhotoBG Studio</a>
        </header>
        <iframe
          title="Smart Customer Ledger"
          src={ledgerUrl}
          style={{ width: "100%", height: "calc(100vh - 96px)", border: 0 }}
          loading="lazy"
        />
      </div>
    </main>
  );
}
