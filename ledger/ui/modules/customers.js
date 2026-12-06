// Customers Master view (F01)
import { openCustomerDetailsPopup } from "./customer-details-popup.js";
import { openCustomerEntryPopup } from "./quick-entry-panel.js";

export async function render(host, state, ctx) {
  const { api, formatPaise, escapeHtml, showToast, openModal, closeModal, rupeesToPaise, refreshHomeHeader } = ctx;

  host.innerHTML = `
    <section class="panel">
      <div class="panel-head">
        <h2>Customer Master</h2>
        <div style="display:flex;gap:8px;align-items:center;">
          <label style="font-size:12px;display:flex;align-items:center;gap:4px;"><input type="checkbox" id="show-arch" /> Show Archived</label>
          <button class="btn btn-blue btn-sm" id="cust-add-btn">+ New Customer</button>
        </div>
      </div>
      <input class="input" id="cust-q" placeholder="Search by name or phone..." style="margin-bottom:12px;" />
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Name</th><th>Phone</th><th class="num">Balance</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody id="cust-tbody"></tbody>
        </table>
      </div>
    </section>
  `;

  let currentCustomers = [];

  async function load() {
    const q = document.getElementById("cust-q").value;
    const arch = document.getElementById("show-arch").checked;
    const res = await api(`/api/customers?q=${encodeURIComponent(q)}&include_archived=${arch}`);
    currentCustomers = res.items || [];
    const tbody = document.getElementById("cust-tbody");
    tbody.innerHTML = currentCustomers
      .map(
        (c) => `
      <tr>
        <td><strong class="cust-name-link" data-id="${c.id}" style="cursor:pointer;color:#0b3d91;text-decoration:underline;" title="Click for Quick Data Entry">${escapeHtml(c.name)}</strong></td>
        <td>${escapeHtml(c.phone_display)}</td>
        <td class="num ${c.balance_paise > 0 ? "bal-due" : c.balance_paise < 0 ? "bal-adv" : "bal-paid"}">${formatPaise(c.balance_paise)}</td>
        <td>${c.archived ? "Archived" : "Active"}</td>
        <td style="display:flex;gap:6px;flex-wrap:wrap;">
          <button type="button" class="btn btn-blue btn-sm data-entry-btn" data-id="${c.id}">Data Entry</button>
          <button type="button" class="view-btn" data-id="${c.id}">&#128065; View</button>
          <button type="button" class="btn btn-outline btn-sm edit-btn" data-id="${c.id}">Edit</button>
          <button type="button" class="btn btn-outline btn-sm arch-btn" data-id="${c.id}" data-arch="${c.archived ? "0" : "1"}">${c.archived ? "Restore" : "Archive"}</button>
        </td>
      </tr>`
      )
      .join("");
  }

  async function refreshAll() {
    await Promise.all([load(), refreshHomeHeader(state.businessDate)]);
  }

  function openEditModal(cust) {
    let allowDup = false;
    const body = openModal(`Edit Customer — ${cust.name}`, `
      <div class="form-row"><label>Customer Name</label><input class="input" id="ec-name" value="${escapeHtml(cust.name)}" /></div>
      <div class="form-row"><label>Phone Number</label><input class="input" id="ec-phone" value="${escapeHtml(cust.phone_display)}" /></div>
      <div id="ec-dup-box" style="display:none;background:#fee2e2;color:#b91c1c;padding:10px;border-radius:8px;font-size:12px;"></div>
      <div style="display:flex;gap:8px;justify-content:flex-end;">
        <button class="btn btn-outline" id="ec-cancel">Cancel</button>
        <button class="btn btn-blue" id="ec-save">Save Changes</button>
      </div>
    `);
    body.querySelector("#ec-cancel").addEventListener("click", closeModal);
    body.querySelector("#ec-save").addEventListener("click", async () => {
      try {
        await api(`/api/customers/${cust.id}`, {
          method: "PUT",
          body: JSON.stringify({
            name: body.querySelector("#ec-name").value,
            phone: body.querySelector("#ec-phone").value,
            allow_duplicate: allowDup,
          }),
        });
        closeModal();
        showToast("Customer updated", "success");
        await refreshAll();
      } catch (err) {
        if (err.status === 409) {
          allowDup = true;
          const box = body.querySelector("#ec-dup-box");
          box.style.display = "block";
          box.textContent = `${err.message}. Click Save Changes again to confirm duplicate phone.`;
        } else {
          showToast(err.message, "error");
        }
      }
    });
  }

  document.getElementById("cust-q").addEventListener("input", load);
  document.getElementById("show-arch").addEventListener("change", load);
  document.getElementById("cust-tbody").addEventListener("click", async (e) => {
    const entryTarget = e.target.closest(".data-entry-btn, .cust-name-link");
    if (entryTarget) {
      const cid = entryTarget.dataset.id;
      state.selectedCustomerId = cid;
      await openCustomerEntryPopup(cid, state, ctx, { onUpdated: refreshAll });
      return;
    }
    const viewBtn = e.target.closest(".view-btn");
    if (viewBtn) {
      const cid = viewBtn.dataset.id;
      state.selectedCustomerId = cid;
      await openCustomerDetailsPopup(cid, state, ctx, { onUpdated: refreshAll });
      return;
    }
    const editBtn = e.target.closest(".edit-btn");
    if (editBtn) {
      const cust = currentCustomers.find((c) => c.id === editBtn.dataset.id);
      if (cust) openEditModal(cust);
      return;
    }
    const archBtn = e.target.closest(".arch-btn");
    if (archBtn) {
      await api(`/api/customers/${archBtn.dataset.id}/archive`, {
        method: "POST",
        body: JSON.stringify({ archived: archBtn.dataset.arch === "1" }),
      });
      showToast("Customer updated", "success");
      await refreshAll();
    }
  });

  document.getElementById("cust-add-btn").addEventListener("click", () => {
    const body = openModal("New Customer", `
      <div class="form-row"><label>Name</label><input class="input" id="cm-name" /></div>
      <div class="form-row"><label>Phone</label><input class="input" id="cm-phone" /></div>
      <div class="form-row"><label>Opening Balance (Rs)</label><input class="input" id="cm-open" type="number" value="0" /></div>
      <button class="btn btn-blue" id="cm-save">Save</button>
    `);
    body.querySelector("#cm-save").addEventListener("click", async () => {
      try {
        await api("/api/customers", {
          method: "POST",
          body: JSON.stringify({
            name: body.querySelector("#cm-name").value,
            phone: body.querySelector("#cm-phone").value,
            opening_balance_paise: rupeesToPaise(body.querySelector("#cm-open").value || "0"),
          }),
        });
        closeModal();
        showToast("Customer created", "success");
        await refreshAll();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  await load();
}
