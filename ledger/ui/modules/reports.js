// Daily Reports & PDF Statement Generator (F09)

export async function render(host, state, ctx) {
  const { api, formatPaise, escapeHtml, localToday } = ctx;
  const today = localToday();

  host.innerHTML = `
    <section class="panel" style="margin-bottom:14px;">
      <div class="panel-head"><h2>Daily Work &amp; Receipts Report</h2></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;">
        <input class="input" id="r-start" type="date" value="${today}" style="width:170px;" />
        <input class="input" id="r-end" type="date" value="${today}" style="width:170px;" />
        <button class="btn btn-blue" id="r-run">Run Report</button>
      </div>
      <div class="kpi-grid" id="r-kpis"></div>
    </section>

    <section class="panel">
      <div class="panel-head"><h2>Customer Account Statement (PDF / Print)</h2></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
        <select class="input" id="stmt-cust" style="min-width:220px;flex:1;"></select>
        <input class="input" id="stmt-start" type="date" style="width:160px;" />
        <input class="input" id="stmt-end" type="date" value="${today}" style="width:160px;" />
        <button class="btn btn-blue" id="stmt-pdf">Download PDF</button>
        <button class="btn btn-outline" id="stmt-html">Print Preview</button>
      </div>
    </section>
  `;

  async function runReport() {
    const s = document.getElementById("r-start").value;
    const e = document.getElementById("r-end").value;
    const d = await api(`/api/reports/daily?start_date=${encodeURIComponent(s)}&end_date=${encodeURIComponent(e)}`);
    document.getElementById("r-kpis").innerHTML = `
      <div class="kpi-card"><span>Work Billed</span><strong>${formatPaise(d.work_paise)}</strong></div>
      <div class="kpi-card"><span>Total Receipts</span><strong style="color:#15803d;">${formatPaise(d.total_receipts_paise)}</strong></div>
      <div class="kpi-card"><span>Cash</span><strong>${formatPaise(d.cash_paise)}</strong></div>
      <div class="kpi-card"><span>PhonePe</span><strong>${formatPaise(d.phonepe_paise)}</strong></div>
      <div class="kpi-card"><span>UPI (Other)</span><strong>${formatPaise(d.upi_paise)}</strong></div>
      <div class="kpi-card"><span>Total Due (Separate)</span><strong style="color:#b91c1c;">${formatPaise(d.total_due_paise)}</strong></div>
      <div class="kpi-card"><span>Total Advances (Separate)</span><strong style="color:#1d4ed8;">${formatPaise(d.total_advance_paise)}</strong></div>
    `;
  }

  const custRes = await api("/api/customers?limit=500");
  document.getElementById("stmt-cust").innerHTML = (custRes.items || [])
    .map((c) => `<option value="${c.id}" ${c.id === state.selectedCustomerId ? "selected" : ""}>${escapeHtml(c.name)} (${escapeHtml(c.phone_display)})</option>`)
    .join("");

  document.getElementById("r-run").addEventListener("click", runReport);
  document.getElementById("stmt-pdf").addEventListener("click", () => {
    const cid = document.getElementById("stmt-cust").value;
    const s = document.getElementById("stmt-start").value;
    const e = document.getElementById("stmt-end").value;
    window.open(`/api/statements/${cid}/pdf?start_date=${encodeURIComponent(s)}&end_date=${encodeURIComponent(e)}`, "_blank");
  });
  document.getElementById("stmt-html").addEventListener("click", () => {
    const cid = document.getElementById("stmt-cust").value;
    const s = document.getElementById("stmt-start").value;
    const e = document.getElementById("stmt-end").value;
    window.open(`/api/statements/${cid}/html?start_date=${encodeURIComponent(s)}&end_date=${encodeURIComponent(e)}`, "_blank");
  });

  await runReport();
}
