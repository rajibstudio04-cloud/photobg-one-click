// Transaction History, Date-wise Filtering, Daily Totals & Correction Trail (F08)

export async function render(host, state, ctx) {
  const { api, formatPaise, escapeHtml, showToast, openModal, closeModal, newIdempotencyKey, refreshHomeHeader, localToday, shiftDate } = ctx;
  const today = localToday();

  host.innerHTML = `
    <section class="panel">
      <div class="panel-head">
        <h2>Transaction History</h2>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button class="btn btn-outline btn-sm" id="h-preset-today">Today</button>
          <button class="btn btn-outline btn-sm" id="h-preset-yest">Yesterday</button>
          <button class="btn btn-outline btn-sm" id="h-preset-all">All Dates</button>
          <button class="btn btn-outline btn-sm" id="hist-clear-cust">All Customers</button>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;margin-bottom:12px;">
        <input class="input" id="h-q" placeholder="Search receipt, name, reason..." />
        <input class="input" id="h-start" type="date" title="Start Date" />
        <input class="input" id="h-end" type="date" title="End Date" />
        <select class="input" id="h-type">
          <option value="">All Types</option>
          <option value="work">Work</option>
          <option value="payment">Payment</option>
          <option value="adjustment">Adjustment</option>
          <option value="reversal">Reversal</option>
        </select>
        <button class="btn btn-blue" id="h-filter-btn">Filter</button>
      </div>
      <div class="kpi-grid" id="h-totals" style="margin-bottom:12px;"></div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Date &amp; Time</th><th>Receipt ID</th><th>Customer</th><th>Type</th><th>Details / Reason</th><th class="num">Amount</th><th>Action</th></tr></thead>
          <tbody id="h-tbody"></tbody>
        </table>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;">
        <span id="h-count" style="font-size:12px;color:#475569;"></span>
        <div style="display:flex;gap:8px;">
          <button class="btn btn-outline btn-sm" id="h-prev">Prev</button>
          <button class="btn btn-outline btn-sm" id="h-next">Next</button>
        </div>
      </div>
    </section>
  `;

  let offset = 0;
  const limit = 50;
  let customerFilter = state.selectedCustomerId || "";

  async function load() {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    if (customerFilter) params.set("customer_id", customerFilter);
    const q = document.getElementById("h-q").value.trim();
    const s = document.getElementById("h-start").value;
    const e = document.getElementById("h-end").value;
    const t = document.getElementById("h-type").value;
    if (q) params.set("q", q);
    if (s) params.set("start_date", s);
    if (e) params.set("end_date", e);
    if (t) params.set("tx_type", t);

    const res = await api(`/api/history?${params.toString()}`);
    const sum = res.summary || { work_paise: 0, payments_paise: 0, adjustments_paise: 0, net_paise: 0 };
    document.getElementById("h-totals").innerHTML = `
      <div class="kpi-card"><span>Filtered Work</span><strong>${formatPaise(sum.work_paise)}</strong></div>
      <div class="kpi-card"><span>Filtered Payments</span><strong style="color:#15803d;">${formatPaise(sum.payments_paise)}</strong></div>
      <div class="kpi-card"><span>Filtered Adjustments</span><strong>${formatPaise(sum.adjustments_paise)}</strong></div>
      <div class="kpi-card"><span>Filtered Net</span><strong>${formatPaise(sum.net_paise)}</strong></div>
    `;

    document.getElementById("h-count").textContent = `Showing ${res.items.length} of ${res.total_count} entries`;
    document.getElementById("h-prev").disabled = offset <= 0;
    document.getElementById("h-next").disabled = offset + limit >= res.total_count;

    document.getElementById("h-tbody").innerHTML = (res.items || [])
      .map((tx) => {
        let details = "";
        if (tx.tx_type === "work" && tx.lines?.length) {
          details = tx.lines.map((l) => `${l.service_snapshot} (${l.quantity})`).join(", ");
        } else if (tx.tx_type === "payment") {
          details = `${(tx.method || "").toUpperCase()} ${tx.reference || ""}`.trim();
        } else {
          details = tx.reason || "";
        }
        if (tx.reversed_by_receipt_id) details += ` [Reversed by ${tx.reversed_by_receipt_id}]`;
        if (tx.reversal_of_receipt_id) details += ` [Reverses ${tx.reversal_of_receipt_id}]`;

        const timeStr = String(tx.created_at || "").slice(11, 19);
        const canReverse = tx.tx_type !== "reversal" && !tx.reversed_by_id;
        return `
          <tr>
            <td><strong>${escapeHtml(tx.business_date)}</strong><br/><small style="color:#64748b;">${escapeHtml(timeStr)}</small></td>
            <td><code>${escapeHtml(tx.receipt_id)}</code></td>
            <td>${escapeHtml(tx.customer_name)}</td>
            <td>${escapeHtml(tx.tx_type.toUpperCase())}</td>
            <td>${escapeHtml(details)}</td>
            <td class="num ${tx.signed_amount_paise > 0 ? "bal-due" : "bal-paid"}">${formatPaise(tx.signed_amount_paise)}</td>
            <td>${canReverse ? `<button class="btn btn-outline-red btn-sm rev-btn" data-id="${tx.id}" data-rcp="${tx.receipt_id}">Reverse</button>` : "-"}</td>
          </tr>
        `;
      })
      .join("");
  }

  document.getElementById("h-preset-today").addEventListener("click", () => {
    document.getElementById("h-start").value = today;
    document.getElementById("h-end").value = today;
    offset = 0;
    load();
  });
  document.getElementById("h-preset-yest").addEventListener("click", () => {
    const y = shiftDate(today, -1);
    document.getElementById("h-start").value = y;
    document.getElementById("h-end").value = y;
    offset = 0;
    load();
  });
  document.getElementById("h-preset-all").addEventListener("click", () => {
    document.getElementById("h-start").value = "";
    document.getElementById("h-end").value = "";
    offset = 0;
    load();
  });
  document.getElementById("hist-clear-cust").addEventListener("click", () => {
    customerFilter = "";
    offset = 0;
    load();
  });
  document.getElementById("h-filter-btn").addEventListener("click", () => { offset = 0; load(); });
  document.getElementById("h-prev").addEventListener("click", () => { offset = Math.max(0, offset - limit); load(); });
  document.getElementById("h-next").addEventListener("click", () => { offset += limit; load(); });

  document.getElementById("h-tbody").addEventListener("click", (e) => {
    if (!e.target.classList.contains("rev-btn")) return;
    const txId = e.target.dataset.id;
    const rcp = e.target.dataset.rcp;
    const idem = newIdempotencyKey("rev");
    const body = openModal(`Reverse Entry ${rcp}`, `
      <div style="font-size:12px;color:#b91c1c;">Reversals create an immutable counter-entry. Original record is preserved.</div>
      <div class="form-row"><label>Reason (Required)</label><input class="input" id="rev-reason" placeholder="e.g. Duplicate entry" /></div>
      <div class="form-row"><label>Operator PIN (if enabled)</label><input class="input" id="rev-pin" type="password" /></div>
      <button class="btn btn-red" id="rev-confirm">Confirm Reversal</button>
    `);
    body.querySelector("#rev-confirm").addEventListener("click", async () => {
      try {
        await api(`/api/transactions/${txId}/reverse`, {
          method: "POST",
          body: JSON.stringify({
            reason: body.querySelector("#rev-reason").value,
            pin: body.querySelector("#rev-pin").value,
            idempotency_key: idem,
          }),
        });
        closeModal();
        showToast("Transaction reversed", "success");
        await Promise.all([load(), refreshHomeHeader()]);
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  await load();
}
