// Backup & Verified Restore view (F10)

export async function render(host, state, ctx) {
  const { api, escapeHtml, showToast, openModal, closeModal, refreshHomeHeader } = ctx;

  host.innerHTML = `
    <section class="panel" style="margin-bottom:14px;">
      <div class="panel-head">
        <h2>Backup Location &amp; Snapshots</h2>
        <button class="btn btn-blue" id="bk-create">Create Verified Backup Now</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
        <input class="input" id="bk-dir" placeholder="Backup folder path (e.g. D:\\PhotoBG_Backups)" style="flex:1;" />
        <button class="btn btn-outline" id="bk-save-dir">Update Folder</button>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>File</th><th>Created</th><th>Customers</th><th>Transactions</th><th>Action</th></tr></thead>
          <tbody id="bk-tbody"></tbody>
        </table>
      </div>
    </section>
  `;

  async function load() {
    const res = await api("/api/backups");
    document.getElementById("bk-dir").value = res.backup_dir || "";
    document.getElementById("bk-tbody").innerHTML = (res.items || [])
      .map(
        (b) => `
      <tr>
        <td><code>${escapeHtml(b.file_name)}</code></td>
        <td>${escapeHtml(b.created_at || "-")}</td>
        <td>${b.customer_count ?? "-"}</td>
        <td>${b.transaction_count ?? "-"}</td>
        <td><button class="btn btn-outline-red btn-sm bk-restore-btn" data-path="${escapeHtml(b.path)}">Preview &amp; Restore</button></td>
      </tr>`
      )
      .join("") || '<tr><td colspan="5" style="color:#64748b;">No backups yet. Click Create Verified Backup Now.</td></tr>';
  }

  document.getElementById("bk-create").addEventListener("click", async () => {
    try {
      await api("/api/backups/create", { method: "POST", body: JSON.stringify({}) });
      showToast("Verified backup created", "success");
      load();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("bk-save-dir").addEventListener("click", async () => {
    try {
      await api("/api/backups/dir", { method: "POST", body: JSON.stringify({ backup_dir: document.getElementById("bk-dir").value }) });
      showToast("Backup folder updated", "success");
      load();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("bk-tbody").addEventListener("click", async (e) => {
    if (!e.target.classList.contains("bk-restore-btn")) return;
    const path = e.target.dataset.path;
    try {
      const prev = await api("/api/backups/preview-restore", { method: "POST", body: JSON.stringify({ path }) });
      const body = openModal("Confirm Backup Restore", `
        <div style="background:#eff6ff;padding:10px;border-radius:8px;font-size:13px;">
          <div><strong>Integrity:</strong> Verified OK</div>
          <div><strong>Customers:</strong> ${prev.customer_count} | <strong>Transactions:</strong> ${prev.transaction_count}</div>
          <div><strong>SHA-256:</strong> <code>${escapeHtml(prev.sha256.slice(0, 16))}...</code></div>
        </div>
        <div style="font-size:12px;color:#b91c1c;">A safety copy of your current live database will be saved automatically before restoring.</div>
        <div class="form-row"><label>Operator PIN (if enabled)</label><input class="input" id="rst-pin" type="password" /></div>
        <button class="btn btn-red" id="rst-go">Confirm &amp; Restore</button>
      `);
      body.querySelector("#rst-go").addEventListener("click", async () => {
        try {
          await api("/api/backups/restore", {
            method: "POST",
            body: JSON.stringify({ path, confirm: true, pin: body.querySelector("#rst-pin").value }),
          });
          closeModal();
          showToast("Backup restored safely", "success");
          refreshHomeHeader();
          load();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  await load();
}
