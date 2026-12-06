// Service Rate Master view (F02)

export async function render(host, state, ctx) {
  const { api, formatPaise, escapeHtml, showToast, rupeesToPaise } = ctx;

  host.innerHTML = `
    <section class="panel">
      <div class="panel-head"><h2>Service Rate Master</h2></div>
      <div style="display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap;">
        <input class="input" id="new-svc-name" placeholder="New service name (e.g. Spiral Binding)" style="flex:2;min-width:180px;" />
        <input class="input" id="new-svc-rate" type="number" step="0.5" placeholder="Rate (Rs)" style="flex:1;min-width:110px;" />
        <button class="btn btn-blue" id="add-svc-btn">+ Add Service</button>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Service</th><th>Rate (Rs)</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody id="svc-tbody"></tbody>
        </table>
      </div>
    </section>
  `;

  async function load() {
    const res = await api("/api/services?include_inactive=true");
    document.getElementById("svc-tbody").innerHTML = (res.items || [])
      .map(
        (s) => `
      <tr data-id="${s.id}">
        <td><strong>${escapeHtml(s.label)}</strong></td>
        <td><input class="input svc-rate-inp" type="number" step="0.5" value="${(s.rate_paise / 100).toFixed(s.rate_paise % 100 ? 2 : 0)}" style="width:110px;" /></td>
        <td>${s.active ? '<span class="badge-pill badge-green">Active</span>' : '<span class="badge-pill badge-red">Inactive</span>'}</td>
        <td style="display:flex;gap:6px;">
          <button class="btn btn-blue btn-sm save-svc">Save Rate</button>
          <button class="btn btn-outline btn-sm toggle-svc" data-active="${s.active ? "0" : "1"}">${s.active ? "Disable" : "Enable"}</button>
        </td>
      </tr>`
      )
      .join("");
  }

  document.getElementById("add-svc-btn").addEventListener("click", async () => {
    try {
      await api("/api/services", {
        method: "POST",
        body: JSON.stringify({
          label: document.getElementById("new-svc-name").value,
          rate_paise: rupeesToPaise(document.getElementById("new-svc-rate").value),
        }),
      });
      document.getElementById("new-svc-name").value = "";
      document.getElementById("new-svc-rate").value = "";
      showToast("Service added", "success");
      load();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("svc-tbody").addEventListener("click", async (e) => {
    const row = e.target.closest("tr");
    if (!row) return;
    const id = row.dataset.id;
    try {
      if (e.target.classList.contains("save-svc")) {
        const rate = rupeesToPaise(row.querySelector(".svc-rate-inp").value);
        await api(`/api/services/${id}`, { method: "PUT", body: JSON.stringify({ rate_paise: rate }) });
        showToast("Rate updated", "success");
        load();
      } else if (e.target.classList.contains("toggle-svc")) {
        await api(`/api/services/${id}`, { method: "PUT", body: JSON.stringify({ active: e.target.dataset.active === "1" }) });
        showToast("Service status updated", "success");
        load();
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  await load();
}
