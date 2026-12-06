// Shared Customer Details & Transaction History Popup (reused by Quick Ledger and Customers views)

function formatRs2(paise) {
  const n = Number(paise || 0);
  const sign = n < 0 ? "-" : "";
  const abs = Math.abs(Math.round(n));
  const rs = Math.floor(abs / 100);
  const rem = abs % 100;
  return `${sign}Rs ${rs}.${String(rem).padStart(2, "0")}`;
}

function formatMethodLabel(method) {
  const m = String(method || "").toLowerCase();
  if (m === "phonepe") return "PhonePe";
  if (m === "upi") return "UPI";
  if (m === "cash") return "Cash";
  return m ? m.toUpperCase() : "Payment";
}

export async function openCustomerDetailsPopup(customerId, state, ctx, callbacks = {}) {
  const { api, rupeesToPaise, escapeHtml, showToast, openModal, closeModal, newIdempotencyKey, refreshHomeHeader, localToday, shiftDate } = ctx;
  const onUpdated = callbacks.onUpdated || (async () => {});
  const onWhatsApp = callbacks.onWhatsApp || null;

  const today = localToday();
  let filterStart = "";
  let filterEnd = today;
  let activePreset = "all";

  const body = openModal("Customer Details", '<div class="loading-box">Loading customer details...</div>', { wide: true });

  async function loadAndRender() {
    const qs = new URLSearchParams();
    if (filterStart) qs.set("start_date", filterStart);
    if (filterEnd) qs.set("end_date", filterEnd);

    const stmt = await api(`/api/statements/${customerId}/json?${qs.toString()}`);
    const cust = stmt.customer;
    document.getElementById("modal-title").textContent = `Customer Details — ${cust.name}`;

    // Group transactions by business_date
    const groups = new Map();
    for (const tx of stmt.entries || []) {
      const key = String(tx.business_date || "");
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(tx);
    }

    const groupedRows = [];
    for (const [bDate, txList] of groups.entries()) {
      groupedRows.push(`
        <tr class="cd-date-group">
          <td colspan="7">Business Date: ${escapeHtml(bDate)}</td>
        </tr>
      `);

      for (const tx of txList) {
        const timeStr = String(tx.created_at || "").slice(11, 19) || "-";
        const balVal = Number(tx.running_balance_paise || 0);
        const balCls = balVal > 0 ? "bal-due" : balVal < 0 ? "bal-adv" : "bal-paid";
        const balLabel = balVal < 0 ? `${formatRs2(Math.abs(balVal))} adv` : formatRs2(balVal);

        if (tx.tx_type === "work" && tx.lines?.length) {
          tx.lines.forEach((line, idx) => {
            const isFirst = idx === 0;
            const isLast = idx === tx.lines.length - 1;
            groupedRows.push(`
              <tr>
                <td>${isFirst ? escapeHtml(timeStr) : ""}</td>
                <td>${isFirst ? `<code>${escapeHtml(tx.receipt_id)}</code>` : ""}</td>
                <td class="cd-svc-col"><strong>${escapeHtml(line.service_snapshot)}</strong></td>
                <td class="num">${line.quantity}</td>
                <td class="num">${formatRs2(line.rate_paise)}</td>
                <td class="num bal-due">${formatRs2(line.line_total_paise)}</td>
                <td class="num ${isLast ? balCls : ""}">${isLast ? balLabel : ""}</td>
              </tr>
            `);
          });
        } else if (tx.tx_type === "payment") {
          const methodName = formatMethodLabel(tx.method);
          const refHtml = tx.reference ? ` <small style="color:#64748b;">(${escapeHtml(tx.reference)})</small>` : "";
          groupedRows.push(`
            <tr>
              <td>${escapeHtml(timeStr)}</td>
              <td><code>${escapeHtml(tx.receipt_id)}</code></td>
              <td class="cd-svc-col"><strong style="color:#15803d;">Payment (${escapeHtml(methodName)})</strong>${refHtml}</td>
              <td class="num">-</td>
              <td class="num">-</td>
              <td class="num bal-paid">${formatRs2(tx.signed_amount_paise)}</td>
              <td class="num ${balCls}">${balLabel}</td>
            </tr>
          `);
        } else {
          const label = tx.tx_type === "reversal" ? "Reversal" : "Adjustment";
          const amtCls = Number(tx.signed_amount_paise) < 0 ? "bal-paid" : "bal-due";
          groupedRows.push(`
            <tr>
              <td>${escapeHtml(timeStr)}</td>
              <td><code>${escapeHtml(tx.receipt_id)}</code></td>
              <td class="cd-svc-col"><strong>${label}:</strong> ${escapeHtml(tx.reason || "-")}</td>
              <td class="num">-</td>
              <td class="num">-</td>
              <td class="num ${amtCls}">${formatRs2(tx.signed_amount_paise)}</td>
              <td class="num ${balCls}">${balLabel}</td>
            </tr>
          `);
        }
      }
    }

    body.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;background:#eff6ff;padding:12px 14px;border-radius:10px;border:1px solid #dbeafe;">
        <div>
          <div style="font-size:17px;font-weight:800;color:#0b3d91;">${escapeHtml(cust.name)}</div>
          <div style="font-size:13px;color:#475569;">Mobile: <strong>${escapeHtml(cust.phone_display)}</strong></div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-green btn-sm" id="cd-pay-btn">Receive Payment</button>
          <button class="btn btn-green btn-sm" id="cd-wa-btn">WhatsApp</button>
          <button class="btn btn-blue btn-sm" id="cd-pdf-btn">PDF Statement</button>
          <button class="btn btn-outline btn-sm" id="cd-print-btn">Print</button>
          <button class="btn btn-outline btn-sm" id="cd-edit-btn">Edit Customer</button>
          <button class="btn btn-outline btn-sm" id="cd-close-btn">Close</button>
        </div>
      </div>

      <div id="cd-inline-panel" style="display:none;background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;padding:12px;"></div>

      <div class="kpi-grid" style="margin-bottom:4px;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));">
        <div class="kpi-card" style="padding:10px;"><span>Previous Due</span><strong style="font-size:16px;">${formatRs2(stmt.period_opening_paise)}</strong></div>
        <div class="kpi-card" style="padding:10px;"><span>Total Work</span><strong style="font-size:16px;">${formatRs2(stmt.total_work_paise)}</strong></div>
        <div class="kpi-card" style="padding:10px;"><span>Total Received</span><strong style="font-size:16px;color:#15803d;">${formatRs2(stmt.total_received_paise)}</strong></div>
        <div class="kpi-card" style="padding:10px;"><span>Pending Due</span><strong style="font-size:16px;color:#b91c1c;">${formatRs2(stmt.due_paise)}</strong></div>
        <div class="kpi-card" style="padding:10px;"><span>Advance Balance</span><strong style="font-size:16px;color:#1d4ed8;">${formatRs2(stmt.advance_paise)}</strong></div>
      </div>

      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:6px 0;">
        <button class="btn btn-sm ${activePreset === "today" ? "btn-blue" : "btn-outline"}" id="cd-f-today">Today</button>
        <button class="btn btn-sm ${activePreset === "yesterday" ? "btn-blue" : "btn-outline"}" id="cd-f-yest">Yesterday</button>
        <button class="btn btn-sm ${activePreset === "all" ? "btn-blue" : "btn-outline"}" id="cd-f-all">All Dates</button>
        <span style="font-size:12px;color:#475569;margin-left:4px;">Custom:</span>
        <input class="input" id="cd-start" type="date" value="${escapeHtml(filterStart)}" style="width:145px;" />
        <input class="input" id="cd-end" type="date" value="${escapeHtml(filterEnd)}" style="width:145px;" />
        <button class="btn btn-blue btn-sm" id="cd-f-apply">Apply</button>
      </div>

      <div class="table-wrap" style="max-height:44vh;overflow-y:auto;border:1px solid #e2e8f0;border-radius:9px;">
        <table class="data-table cd-history-table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Receipt ID</th>
              <th>Service / Payment</th>
              <th class="num">Quantity</th>
              <th class="num">Rate</th>
              <th class="num">Amount</th>
              <th class="num">Running Bal</th>
            </tr>
          </thead>
          <tbody>
            ${groupedRows.join("") || '<tr><td colspan="7" style="color:#64748b;">No transactions in selected date range.</td></tr>'}
          </tbody>
        </table>
      </div>
    `;

    // Filter bindings
    body.querySelector("#cd-f-today").addEventListener("click", () => {
      activePreset = "today";
      filterStart = today;
      filterEnd = today;
      loadAndRender();
    });
    body.querySelector("#cd-f-yest").addEventListener("click", () => {
      const y = shiftDate(today, -1);
      activePreset = "yesterday";
      filterStart = y;
      filterEnd = y;
      loadAndRender();
    });
    body.querySelector("#cd-f-all").addEventListener("click", () => {
      activePreset = "all";
      filterStart = "";
      filterEnd = today;
      loadAndRender();
    });
    body.querySelector("#cd-f-apply").addEventListener("click", () => {
      activePreset = "custom";
      filterStart = body.querySelector("#cd-start").value;
      filterEnd = body.querySelector("#cd-end").value || today;
      loadAndRender();
    });

    // Action bindings
    body.querySelector("#cd-close-btn").addEventListener("click", closeModal);
    body.querySelector("#cd-pdf-btn").addEventListener("click", () => {
      window.open(`/api/statements/${customerId}/pdf?start_date=${encodeURIComponent(filterStart)}&end_date=${encodeURIComponent(filterEnd)}`, "_blank");
    });
    body.querySelector("#cd-print-btn").addEventListener("click", () => {
      window.open(`/api/statements/${customerId}/html?start_date=${encodeURIComponent(filterStart)}&end_date=${encodeURIComponent(filterEnd)}`, "_blank");
    });
    body.querySelector("#cd-wa-btn").addEventListener("click", async () => {
      if (onWhatsApp) {
        await onWhatsApp(customerId);
      } else {
        const mod = await import("./ledger-workspace.js");
        await mod.openWhatsAppPreviewModal(customerId, state, ctx);
      }
    });

    // Inline Receive Payment inside popup
    body.querySelector("#cd-pay-btn").addEventListener("click", () => {
      const bDate = state.businessDate || today;
      const isBackdated = bDate !== today;
      const idem = newIdempotencyKey("pay");
      const panel = body.querySelector("#cd-inline-panel");
      panel.style.display = "block";
      panel.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <strong style="color:#15803d;">Receive Payment (${escapeHtml(bDate)})</strong>
          <button class="btn btn-outline btn-sm" id="cdp-cancel">Cancel</button>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;align-items:end;">
          <div class="form-row"><label>Amount (Rs)</label><input class="input" id="cdp-amt" type="number" step="0.5" min="0.5" /></div>
          <div class="form-row"><label>Method</label>
            <select class="input" id="cdp-method"><option value="cash">Cash</option><option value="phonepe">PhonePe</option><option value="upi">UPI</option></select>
          </div>
          <div class="form-row"><label>Reference (Optional)</label><input class="input" id="cdp-ref" /></div>
          ${isBackdated ? `<div class="form-row"><label>PIN (if enabled)</label><input class="input" id="cdp-pin" type="password" /></div>` : ""}
          <button class="btn btn-green" id="cdp-save">Save Payment</button>
        </div>
      `;
      panel.querySelector("#cdp-cancel").addEventListener("click", () => { panel.style.display = "none"; });
      panel.querySelector("#cdp-save").addEventListener("click", async () => {
        try {
          await api("/api/payments", {
            method: "POST",
            body: JSON.stringify({
              customer_id: customerId,
              amount_paise: rupeesToPaise(panel.querySelector("#cdp-amt").value),
              method: panel.querySelector("#cdp-method").value,
              reference: panel.querySelector("#cdp-ref").value,
              business_date: bDate,
              pin: panel.querySelector("#cdp-pin")?.value || "",
              idempotency_key: idem,
            }),
          });
          showToast("Payment recorded", "success");
          await Promise.all([loadAndRender(), refreshHomeHeader(bDate), onUpdated()]);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    // Inline Edit Customer inside popup
    body.querySelector("#cd-edit-btn").addEventListener("click", () => {
      let allowDup = false;
      const panel = body.querySelector("#cd-inline-panel");
      panel.style.display = "block";
      panel.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <strong style="color:#0b3d91;">Edit Customer</strong>
          <button class="btn btn-outline btn-sm" id="cde-cancel">Cancel</button>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr auto;gap:8px;align-items:end;">
          <div class="form-row"><label>Name</label><input class="input" id="cde-name" value="${escapeHtml(cust.name)}" /></div>
          <div class="form-row"><label>Phone</label><input class="input" id="cde-phone" value="${escapeHtml(cust.phone_display)}" /></div>
          <button class="btn btn-blue" id="cde-save">Save Changes</button>
        </div>
        <div id="cde-dup" style="display:none;color:#b91c1c;font-size:12px;margin-top:6px;"></div>
      `;
      panel.querySelector("#cde-cancel").addEventListener("click", () => { panel.style.display = "none"; });
      panel.querySelector("#cde-save").addEventListener("click", async () => {
        try {
          await api(`/api/customers/${customerId}`, {
            method: "PUT",
            body: JSON.stringify({
              name: panel.querySelector("#cde-name").value,
              phone: panel.querySelector("#cde-phone").value,
              allow_duplicate: allowDup,
            }),
          });
          showToast("Customer updated", "success");
          await Promise.all([loadAndRender(), onUpdated()]);
        } catch (err) {
          if (err.status === 409) {
            allowDup = true;
            const dupEl = panel.querySelector("#cde-dup");
            dupEl.style.display = "block";
            dupEl.textContent = `${err.message}. Click Save Changes again to confirm duplicate phone.`;
          } else {
            showToast(err.message, "error");
          }
        }
      });
    });
  }

  await loadAndRender();
}
