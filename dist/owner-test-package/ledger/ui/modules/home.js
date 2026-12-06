// Home Overview & Evening Reminder List (F07, F09)

export async function render(host, state, ctx) {
  const { api, formatPaise, escapeHtml, showToast, refreshHomeHeader, navigate } = ctx;
  const [home, rem] = await Promise.all([api("/api/home"), api("/api/reminders/status")]);
  const d = home.daily;

  host.innerHTML = `
    <div class="kpi-grid">
      <div class="kpi-card"><span>Today's Work</span><strong>${formatPaise(d.work_paise)}</strong></div>
      <div class="kpi-card"><span>Today's Receipts</span><strong style="color:#15803d;">${formatPaise(d.total_receipts_paise)}</strong></div>
      <div class="kpi-card"><span>Total Due (All Customers)</span><strong style="color:#b91c1c;">${formatPaise(d.total_due_paise)}</strong></div>
      <div class="kpi-card"><span>Total Advances</span><strong style="color:#1d4ed8;">${formatPaise(d.total_advance_paise)}</strong></div>
      <div class="kpi-card"><span>Active Customers</span><strong>${d.active_customers}</strong></div>
    </div>

    <section class="panel">
      <div class="panel-head">
        <h2>Outstanding Customers &amp; Evening Reminder (${rem.outstanding_count})</h2>
        <div style="display:flex;gap:8px;align-items:center;">
          <span style="font-size:12px;color:#475569;">Reminder: ${escapeHtml(rem.reminder_time)} (${rem.enabled ? "On" : "Off"})</span>
          <button class="btn btn-outline btn-sm" id="home-snooze">Snooze 30m</button>
          <button class="btn btn-outline btn-sm" id="home-dismiss">Dismiss Today</button>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Customer</th><th>Phone</th><th>Overdue Age</th><th class="num">Due Amount</th><th>Action</th></tr></thead>
          <tbody>
            ${
              rem.outstanding.length
                ? rem.outstanding
                    .map(
                      (o) => `
                  <tr>
                    <td><strong>${escapeHtml(o.name)}</strong></td>
                    <td>${escapeHtml(o.phone_display)}</td>
                    <td><span class="badge-pill badge-red">${o.overdue_days} day(s)</span></td>
                    <td class="num bal-due">${formatPaise(o.due_paise)}</td>
                    <td><button class="btn btn-blue btn-sm open-ledger-btn" data-id="${o.customer_id}">Open in Ledger</button></td>
                  </tr>`
                    )
                    .join("")
                : '<tr><td colspan="5" style="color:#64748b;">No outstanding dues.</td></tr>'
            }
          </tbody>
        </table>
      </div>
    </section>
  `;

  host.querySelectorAll(".open-ledger-btn").forEach((b) => {
    b.addEventListener("click", () => navigate("ledger", { customerId: b.dataset.id }));
  });
  document.getElementById("home-snooze").addEventListener("click", async () => {
    await api("/api/reminders/snooze", { method: "POST", body: JSON.stringify({ minutes: 30 }) });
    showToast("Reminder snoozed 30 minutes");
    refreshHomeHeader();
  });
  document.getElementById("home-dismiss").addEventListener("click", async () => {
    await api("/api/reminders/dismiss", { method: "POST", body: JSON.stringify({}) });
    showToast("Reminder dismissed for today");
    refreshHomeHeader();
  });
}
