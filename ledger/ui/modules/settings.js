// Settings, Evening Reminder, Operator PIN & Audit Trail (F07, F12)

export async function render(host, state, ctx) {
  const { api, escapeHtml, showToast, refreshHomeHeader } = ctx;
  const [settings, audit] = await Promise.all([api("/api/settings"), api("/api/security/audit?limit=40")]);

  const bp = settings.business_profile || { business_name: "", business_phone: "", editable: true, source: "unset" };

  host.innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px;margin-bottom:14px;">
      <section class="panel">
        <div class="panel-head"><h2>Business Profile &amp; Evening Reminder</h2></div>
        ${bp.source === "photobg" ? '<p style="font-size:12px;color:#475569;margin:0 0 8px;">Managed by PhotoBG Business Profile (read-only here).</p>' : ""}
        <div class="form-row" style="margin-bottom:10px;"><label>Business Name (shown on WhatsApp, PDF, colour statement)</label><input class="input" id="set-shop" maxlength="80" value="${escapeHtml(bp.business_name || "")}" ${bp.editable ? "" : "disabled"} /></div>
        <div class="form-row" style="margin-bottom:10px;"><label>Business Phone</label><input class="input" id="set-phone" value="${escapeHtml(bp.business_phone || "")}" ${bp.editable ? "" : "disabled"} /></div>
        <div class="form-row" style="margin-bottom:10px;"><label>Evening Reminder Time (24h HH:MM)</label><input class="input" id="set-rem-time" type="time" value="${escapeHtml(settings.reminder_time || "20:30")}" /></div>
        <label style="display:flex;align-items:center;gap:6px;margin-bottom:12px;"><input type="checkbox" id="set-rem-en" ${settings.reminder_enabled === "true" ? "checked" : ""} /> Enable Evening Reminder</label>
        <button class="btn btn-blue" id="set-save">Save Settings</button>
      </section>

      <section class="panel">
        <div class="panel-head"><h2>Operator PIN Lock (Optional)</h2></div>
        <p style="font-size:12px;color:#475569;margin-top:0;">Protects adjustments, transaction reversals, and backup restores. Status: <strong>${settings.pin_configured === "true" ? "PIN Enabled" : "No PIN Set"}</strong></p>
        <div class="form-row" style="margin-bottom:10px;"><label>Current PIN (if set)</label><input class="input" id="pin-cur" type="password" /></div>
        <div class="form-row" style="margin-bottom:12px;"><label>New PIN (4-12 digits, leave blank to remove)</label><input class="input" id="pin-new" type="password" /></div>
        <button class="btn btn-blue" id="pin-save">Update PIN</button>
      </section>
    </div>

    <section class="panel">
      <div class="panel-head"><h2>Recent Security &amp; Audit Log</h2></div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Entity</th></tr></thead>
          <tbody>
            ${(audit.items || [])
              .map(
                (a) => `<tr><td>${escapeHtml(a.created_at)}</td><td>${escapeHtml(a.actor)}</td><td><code>${escapeHtml(a.action)}</code></td><td>${escapeHtml(a.entity_type)}</td></tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </section>
  `;

  document.getElementById("set-save").addEventListener("click", async () => {
    try {
      await api("/api/settings", {
        method: "POST",
        body: JSON.stringify({
          ...(bp.editable ? { shop_name: document.getElementById("set-shop").value, shop_phone: document.getElementById("set-phone").value } : {}),
          reminder_time: document.getElementById("set-rem-time").value,
          reminder_enabled: document.getElementById("set-rem-en").checked ? "true" : "false",
        }),
      });
      showToast("Settings saved", "success");
      refreshHomeHeader();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("pin-save").addEventListener("click", async () => {
    try {
      await api("/api/security/pin", {
        method: "POST",
        body: JSON.stringify({
          current_pin: document.getElementById("pin-cur").value,
          new_pin: document.getElementById("pin-new").value,
        }),
      });
      showToast("Operator PIN updated", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}
