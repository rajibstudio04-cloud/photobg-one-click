// 3-Column Quick Ledger Workspace (Customer List | Daily Transaction Overview | Account Summary)
import { openCustomerDetailsPopup } from "./customer-details-popup.js";
import { openCustomerEntryPopup } from "./quick-entry-panel.js";
import { renderColourStatementCanvas } from "./whatsapp-statement-image.js";

export async function openWhatsAppPreviewModal(customerId, state, ctx) {
  const { api, escapeHtml, openModal, localToday } = ctx;
  const bDate = state.businessDate || localToday();
  let shareMode = "send_all"; // Default: Send All (Photo + Text + PDF)
  let template = "detailed_statement";

  const body = openModal("WhatsApp Statement", '<div class="loading-box">Loading WhatsApp preview...</div>', { wide: true });

  async function loadPreview() {
    const reqTemplate = shareMode === "send_all" ? "detailed_statement" : template;
    const prev = await api(`/api/whatsapp/preview/${customerId}?date=${encodeURIComponent(bDate)}&template=${encodeURIComponent(reqTemplate)}`);
    document.getElementById("modal-title").textContent = `WhatsApp — ${prev.customer_name}`;

    const showImage = shareMode === "send_all" || shareMode === "colour_photo";
    const showPdf = shareMode === "send_all" || shareMode === "statement_pdf";
    const showText = shareMode === "text_message";
    const profileReady = !!(prev.business_profile && prev.business_profile.configured);

    body.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px;color:#475569;">
        <span>Recipient: <strong>${escapeHtml(prev.phone_display)}</strong> • Date: <strong>${escapeHtml(prev.business_date)}</strong></span>
        <span>Desktop App: <strong>${prev.desktop_installed ? "Detected" : "Not Detected"}</strong></span>
      </div>

      ${profileReady ? "" : `<div style="background:#fef2f2;border:1px solid #fecaca;color:#b91c1c;border-radius:10px;padding:10px;font-size:13px;font-weight:600;">Business Name is not set. Open Settings &gt; Business Profile and enter your Business Name before sharing.</div>`}

      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
        <button type="button" class="btn btn-sm ${shareMode === "send_all" ? "btn-blue" : "btn-outline"}" id="wa-mode-send-all">Send All (Default)</button>
        <button type="button" class="btn btn-sm ${shareMode === "colour_photo" ? "btn-blue" : "btn-outline"}" id="wa-mode-photo">Colour Photo</button>
        <button type="button" class="btn btn-sm ${shareMode === "statement_pdf" ? "btn-blue" : "btn-outline"}" id="wa-mode-pdf">Statement PDF</button>
        <button type="button" class="btn btn-sm ${shareMode === "text_message" ? "btn-blue" : "btn-outline"}" id="wa-mode-text">Text Message</button>
      </div>

      ${
        showImage
          ? `
        <div id="wa-img-section" style="display:grid;gap:8px;">
          <div style="border:1px solid #cbd5e1;border-radius:10px;overflow:hidden;background:#f8fafc;padding:8px;text-align:center;">
            <img id="wa-img-preview" alt="Colour Account Statement" style="max-width:100%;height:auto;border-radius:8px;box-shadow:0 4px 14px rgba(15,23,42,0.1);" />
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button type="button" class="btn btn-blue btn-sm" id="wa-save-png">Save Image (PNG)</button>
            <button type="button" class="btn btn-outline btn-sm" id="wa-save-jpg">Save JPG</button>
            <button type="button" class="btn btn-green btn-sm" id="wa-copy-img">Copy Image</button>
            ${showPdf ? '<button type="button" class="btn btn-outline btn-sm" id="wa-dl-pdf">Download PDF Statement</button>' : ""}
          </div>
        </div>`
          : ""
      }

      ${
        showPdf && !showImage
          ? `
        <div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:10px;padding:12px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
          <div>
            <strong style="color:#0b3d91;">Owner-Approved PDF Statement Ready</strong>
            <div style="font-size:12px;color:#475569;">Date: ${escapeHtml(bDate)} • Generated from verified saved ledger transactions.</div>
          </div>
          <button type="button" class="btn btn-blue btn-sm" id="wa-dl-pdf">Download PDF Statement</button>
        </div>`
          : ""
      }

      ${
        showText
          ? `
        <div id="wa-txt-section" style="display:grid;gap:8px;">
          ${
            shareMode === "text_message"
              ? `<div style="display:flex;gap:6px;flex-wrap:wrap;">
                  <button type="button" class="btn btn-sm ${template === "quick_reminder" ? "btn-blue" : "btn-outline"}" data-tpl="quick_reminder">Quick Reminder</button>
                  <button type="button" class="btn btn-sm ${template === "detailed_statement" ? "btn-blue" : "btn-outline"}" data-tpl="detailed_statement">Detailed Statement</button>
                  <button type="button" class="btn btn-sm ${template === "payment_receipt" ? "btn-blue" : "btn-outline"}" data-tpl="payment_receipt">Payment Receipt</button>
                </div>`
              : ""
          }
          <div class="form-row">
            <label>${shareMode === "send_all" ? "Complete Statement Text (from verified saved ledger)" : "Edit Message (from verified saved ledger)"}</label>
            <textarea class="input" id="wa-msg" rows="${shareMode === "send_all" ? "6" : "10"}" style="font-family:'Segoe UI',sans-serif;">${escapeHtml(prev.message)}</textarea>
          </div>
        </div>`
          : ""
      }

      ${!showText && prev.caption ? `<div class="form-row"><label>WhatsApp caption (details are inside the attached statement)</label><pre id="wa-caption" style="margin:0;white-space:pre-wrap;font-family:'Segoe UI',sans-serif;font-size:13px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:8px;">${escapeHtml(prev.caption)}</pre></div>` : ""}

      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button type="button" class="btn btn-green" id="wa-open-whatsapp" style="flex:1;" ${profileReady ? "" : "disabled"}>Open WhatsApp</button>
        ${showText ? '<button type="button" class="btn btn-outline" id="wa-copy">Copy Text</button>' : ""}
        <button type="button" class="btn btn-outline" id="wa-browser">Browser Fallback</button>
        ${showImage || showPdf ? '<button type="button" class="btn btn-blue btn-sm" id="wa-open-folder">Open File Folder (Drag &amp; Drop)</button>' : ""}
      </div>

      <label style="display:flex;align-items:center;gap:6px;font-size:12px;color:#475569;">
        <input type="checkbox" id="wa-confirm-draft" checked />
        ${showText ? "Allow adding the text above to this chat's message box (WhatsApp adds it to any unsent text already there)" : "Put the short caption in the chat's message box (WhatsApp adds it to any unsent text already there; untick to leave the box untouched)"}
      </label>

      <div style="font-size:12px;color:#b91c1c;">No auto-send: Open WhatsApp opens this customer's chat${showText ? " with the text" : " with the short caption"}${showImage || showPdf ? " and makes the attachment ready" : ""}. Check the chat name${showImage || showPdf ? ", press Ctrl+V once, check the preview" : ""} and press Send yourself.</div>
      <div id="wa-steps" style="display:none;gap:6px;border:1px solid #cbd5e1;border-radius:10px;padding:10px;background:#f8fafc;"></div>
      <div id="wa-status" style="font-size:12px;color:#0b3d91;font-weight:600;"></div>
    `;

    const statusEl = body.querySelector("#wa-status");
    const msgEl = body.querySelector("#wa-msg");
    let statementCanvas = null;

    if (showImage && prev.statement) {
      statementCanvas = renderColourStatementCanvas(prev.statement);
      body.querySelector("#wa-img-preview").src = statementCanvas.toDataURL("image/png");
    }

    body.querySelector("#wa-mode-send-all").addEventListener("click", () => { shareMode = "send_all"; loadPreview(); });
    body.querySelector("#wa-mode-photo").addEventListener("click", () => { shareMode = "colour_photo"; loadPreview(); });
    body.querySelector("#wa-mode-pdf").addEventListener("click", () => { shareMode = "statement_pdf"; loadPreview(); });
    body.querySelector("#wa-mode-text").addEventListener("click", () => { shareMode = "text_message"; template = "detailed_statement"; loadPreview(); });

    body.querySelectorAll("[data-tpl]").forEach((btn) => {
      btn.addEventListener("click", () => {
        template = btn.dataset.tpl;
        loadPreview();
      });
    });

    if (body.querySelector("#wa-dl-pdf")) {
      body.querySelector("#wa-dl-pdf").addEventListener("click", () => {
        window.open(`/api/statements/${customerId}/pdf?start_date=${encodeURIComponent(bDate)}&end_date=${encodeURIComponent(bDate)}`, "_blank");
      });
    }

    if (statementCanvas) {
      const safeName = String(prev.customer_name || "customer").replace(/[^a-zA-Z0-9_-]+/g, "_");
      body.querySelector("#wa-save-png").addEventListener("click", () => {
        const a = document.createElement("a");
        a.href = statementCanvas.toDataURL("image/png");
        a.download = `statement_${safeName}_${bDate}.png`;
        a.click();
        statusEl.textContent = "Saved PNG statement image. Attach it in WhatsApp manually.";
      });
      body.querySelector("#wa-save-jpg").addEventListener("click", () => {
        const a = document.createElement("a");
        a.href = statementCanvas.toDataURL("image/jpeg", 0.95);
        a.download = `statement_${safeName}_${bDate}.jpg`;
        a.click();
        statusEl.textContent = "Saved JPG statement image. Attach it in WhatsApp manually.";
      });
      body.querySelector("#wa-copy-img").addEventListener("click", async () => {
        try {
          const blob = await new Promise((resolve) => statementCanvas.toBlob(resolve, "image/png"));
          if (navigator.clipboard && window.ClipboardItem && blob) {
            await navigator.clipboard.write([new window.ClipboardItem({ "image/png": blob })]);
            statusEl.textContent = "Statement image copied! Open WhatsApp and press Ctrl+V to paste.";
          } else {
            throw new Error("Clipboard image write not supported");
          }
        } catch {
          statusEl.textContent = "Browser clipboard unavailable. Click Open WhatsApp (uses Windows clipboard) or Save Image.";
        }
      });
    }

    let lastSavedFiles = [];
    let steps = [];
    const stepsEl = body.querySelector("#wa-steps");
    const ITEM_LABEL = { photo: "Colour Photo", pdf: "Statement PDF", text: "Text Message" };
    const STATUS_LABEL = {
      prepared_waiting_for_owner: "Waiting — click its button when the previous item is done",
      on_clipboard_pending_owner_paste: "On clipboard — press Ctrl+V in the checked WhatsApp chat",
      in_composer_pending_owner_review: "In WhatsApp message box — review it",
      owner_confirmed: "Owner saw the preview — press Send yourself",
      owner_not_seen: "Not seen — use Open File Folder and drag the file into the chat",
    };

    function currentImage() {
      return statementCanvas ? statementCanvas.toDataURL("image/png") : null;
    }

    function confirmDraftIfNeeded() {
      const confirmDraftEl = body.querySelector("#wa-confirm-draft");
      let ok = confirmDraftEl ? confirmDraftEl.checked : true;
      if (!ok) ok = window.confirm("Placing text may overwrite an existing unsent draft in this chat. Continue?");
      return ok;
    }

    function renderSteps() {
      if (!steps.length) { stepsEl.style.display = "none"; return; }
      stepsEl.style.display = "grid";
      stepsEl.innerHTML = `<strong style="font-size:12px;color:#0b3d91;">WhatsApp steps (nothing is sent automatically)</strong>` +
        steps.map((st, i) => `
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;font-size:12px;">
            <span style="min-width:150px;"><strong>${i + 1}. ${ITEM_LABEL[st.item]}</strong></span>
            <span style="flex:1;min-width:180px;color:#475569;">${escapeHtml(STATUS_LABEL[st.status] || st.status)}</span>
            ${st.status === "prepared_waiting_for_owner" || st.status === "owner_not_seen"
              ? `<button type="button" class="btn btn-blue btn-sm" data-stage="${st.item}">${st.item === "text" ? "Put Text in Chat" : "Copy " + ITEM_LABEL[st.item]}</button>` : ""}
            ${st.status === "on_clipboard_pending_owner_paste" || st.status === "in_composer_pending_owner_review"
              ? `<button type="button" class="btn btn-green btn-sm" data-seen="${st.item}">I see it in WhatsApp</button>
                 <button type="button" class="btn btn-outline btn-sm" data-notseen="${st.item}">Not appearing</button>` : ""}
            ${st.file ? `<button type="button" class="btn btn-outline btn-sm" data-folder="${escapeHtml(st.file)}">Open File Folder</button>` : ""}
          </div>`).join("");
      stepsEl.querySelectorAll("[data-stage]").forEach((b) => b.addEventListener("click", () => stageItem(b.dataset.stage)));
      stepsEl.querySelectorAll("[data-seen]").forEach((b) => b.addEventListener("click", () => confirmItem(b.dataset.seen, true)));
      stepsEl.querySelectorAll("[data-notseen]").forEach((b) => b.addEventListener("click", () => confirmItem(b.dataset.notseen, false)));
      stepsEl.querySelectorAll("[data-folder]").forEach((b) => b.addEventListener("click", () =>
        api("/api/whatsapp/open-folder", { method: "POST", body: JSON.stringify({ file_path: b.dataset.folder }) })));
    }

    function setStep(item, patch) {
      steps = steps.map((st) => (st.item === item ? { ...st, ...patch } : st));
      renderSteps();
    }

    async function stageItem(item) {
      if (item === "text" && !confirmDraftIfNeeded()) {
        statusEl.textContent = "Cancelled to preserve the existing WhatsApp draft.";
        return;
      }
      statusEl.textContent = `Preparing ${ITEM_LABEL[item]}...`;
      try {
        const res = await api(`/api/whatsapp/stage/${customerId}`, {
          method: "POST",
          body: JSON.stringify({
            item,
            business_date: bDate,
            snapshot_id: prev.snapshot_id,
            image_base64: item === "photo" ? currentImage() : null,
            message: item === "text" && msgEl ? msgEl.value : "",
            confirm_overwrite_draft: true,
          }),
        });
        if (res.staged) setStep(item, { status: res.status, file: res.file || null });
        statusEl.textContent = res.notice;
      } catch (err) {
        statusEl.textContent = `Error: ${err.message}`;
      }
    }

    async function confirmItem(item, seen) {
      await api(`/api/whatsapp/confirm/${customerId}`, { method: "POST", body: JSON.stringify({ item, seen }) });
      setStep(item, { status: seen ? "owner_confirmed" : "owner_not_seen" });
      const next = steps.find((st) => st.status === "prepared_waiting_for_owner");
      statusEl.textContent = seen
        ? (next ? `Press Send in WhatsApp yourself, then click "${next.item === "text" ? "Put Text in Chat" : "Copy " + ITEM_LABEL[next.item]}".` : "All selected items are ready in WhatsApp. Press Send yourself.")
        : "Click Open File Folder and drag the file into the WhatsApp chat, or click the Copy button to try the clipboard again.";
    }

    async function launchWhatsApp(useBrowserFallback) {
      statusEl.textContent = "Preparing statement and opening WhatsApp...";
      try {
        const imageBase64 = showImage ? currentImage() : null;
        let confirmDraft = true;
        if (shareMode !== "text_message") {
          const cb = body.querySelector("#wa-confirm-draft");
          confirmDraft = cb ? cb.checked : true;
        } else {
          confirmDraft = confirmDraftIfNeeded();
          if (!confirmDraft) {
            statusEl.textContent = "Cancelled to preserve existing WhatsApp draft. Use Colour Photo or Statement PDF mode to open chat without text.";
            return;
          }
        }
        const res = await api(`/api/whatsapp/launch/${customerId}`, {
          method: "POST",
          body: JSON.stringify({
            share_mode: shareMode,
            image_only: shareMode === "colour_photo",
            image_base64: imageBase64,
            message: showText && msgEl ? msgEl.value : "",
            use_browser_fallback: useBrowserFallback,
            business_date: bDate,
            template: reqTemplate,
            snapshot_id: prev.snapshot_id,
            confirm_overwrite_draft: confirmDraft,
          }),
        });
        lastSavedFiles = res.saved_files || [];
        steps = res.steps || [];
        renderSteps();
        statusEl.textContent = res.notice;
      } catch (err) {
        statusEl.textContent = `Error: ${err.message}`;
      }
    }

    body.querySelector("#wa-open-whatsapp").addEventListener("click", () => launchWhatsApp(false));
    body.querySelector("#wa-browser").addEventListener("click", () => launchWhatsApp(true));
    if (body.querySelector("#wa-open-folder")) {
      body.querySelector("#wa-open-folder").addEventListener("click", async () => {
        if (!lastSavedFiles.length) {
          await launchWhatsApp(false);
        }
        await api("/api/whatsapp/open-folder", {
          method: "POST",
          body: JSON.stringify({ file_path: lastSavedFiles[0] || null }),
        });
      });
    }

    if (showText && body.querySelector("#wa-copy")) {
      body.querySelector("#wa-copy").addEventListener("click", async () => {
        await navigator.clipboard.writeText(msgEl.value);
        await api(`/api/whatsapp/copied/${customerId}`, { method: "POST", body: JSON.stringify({}) });
        statusEl.textContent = "Text message copied to clipboard (not marked as delivered).";
      });
    }
  }

  await loadPreview();
}

export async function render(host, state, ctx) {
  const { api, formatPaise, rupeesToPaise, escapeHtml, showToast, openModal, closeModal, refreshHomeHeader, localToday, shiftDate, navigate } = ctx;
  if (!state.businessDate) state.businessDate = localToday();

  host.innerHTML = `
    <div class="panel" style="margin-bottom:12px;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:10px 14px;">
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
        <strong style="color:#0b3d91;font-size:14px;">Business Date:</strong>
        <button class="btn btn-outline btn-sm" id="ql-prev-day">&lt; Prev Day</button>
        <input class="input" id="ql-date" type="date" value="${escapeHtml(state.businessDate)}" style="width:155px;font-weight:700;" />
        <button class="btn btn-outline btn-sm" id="ql-next-day">Next Day &gt;</button>
        <button class="btn btn-blue btn-sm" id="ql-today">Today</button>
      </div>
      <div id="ql-date-badge" class="badge-pill badge-blue">Current Date</div>
    </div>

    <div class="ledger-grid">
      <section class="panel">
        <div class="panel-head">
          <h2>Customers</h2>
          <button class="btn btn-blue btn-sm" id="btn-new-cust">+ New</button>
        </div>
        <input class="input" id="cust-search" placeholder="Search name or phone..." />
        <div class="customer-list" id="cust-list"><div style="color:#64748b;">Loading...</div></div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <h2>Daily Transaction Overview</h2>
          <span style="font-size:12px;color:#475569;">Click any customer name to enter work/payment</span>
        </div>
        <div class="kpi-grid" id="daily-overview-kpis" style="grid-template-columns:repeat(auto-fit,minmax(130px,1fr));margin-bottom:12px;"></div>
        <div class="table-wrap" style="max-height:50vh;overflow-y:auto;border:1px solid #e2e8f0;border-radius:9px;">
          <table class="data-table">
            <thead>
              <tr><th>Time</th><th>Receipt</th><th>Customer</th><th>Type</th><th>Details</th><th class="num">Amount</th></tr>
            </thead>
            <tbody id="daily-overview-tbody"></tbody>
          </table>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <h2>Account Summary</h2>
          <span class="badge-pill badge-blue" id="sum-cust-name">Select customer</span>
        </div>
        <div class="summary-rows" id="summary-rows">
          <div style="color:#64748b;">Select a customer from the left list to view balance.</div>
        </div>
        <div class="action-stack">
          <button class="btn btn-green" id="btn-whatsapp" disabled>WhatsApp</button>
          <div class="action-pair">
            <button class="btn btn-blue" id="btn-pdf-stmt" disabled>PDF Statement</button>
            <button class="btn btn-outline" id="btn-print-stmt" disabled>Print View</button>
          </div>
          <button class="btn btn-outline btn-sm" id="btn-cust-history" disabled>Customer History</button>
        </div>
      </section>
    </div>
  `;

  let customers = [];

  function updateDateBadge() {
    const today = localToday();
    const isToday = state.businessDate === today;
    const badge = document.getElementById("ql-date-badge");
    const inp = document.getElementById("ql-date");
    if (inp) inp.value = state.businessDate;
    if (isToday) {
      badge.className = "badge-pill badge-blue";
      badge.textContent = `Today (${today})`;
    } else if (state.businessDate < today) {
      badge.className = "badge-pill badge-red";
      badge.textContent = `Backdated Entry: ${state.businessDate}`;
    } else {
      badge.className = "badge-pill badge-blue";
      badge.textContent = `Selected Date: ${state.businessDate}`;
    }
  }

  async function setBusinessDate(newDate) {
    if (!newDate) return;
    state.businessDate = newDate;
    updateDateBadge();
    await Promise.all([loadDailyOverview(), loadSummary(), refreshHomeHeader(state.businessDate)]);
  }

  async function loadDailyOverview() {
    const d = encodeURIComponent(state.businessDate);
    const [rep, hist] = await Promise.all([
      api(`/api/reports/daily?start_date=${d}&end_date=${d}`),
      api(`/api/history?start_date=${d}&end_date=${d}&limit=30`),
    ]);
    document.getElementById("daily-overview-kpis").innerHTML = `
      <div class="kpi-card" style="padding:10px;"><span>Work Billed</span><strong style="font-size:17px;">${formatPaise(rep.work_paise)}</strong></div>
      <div class="kpi-card" style="padding:10px;"><span>Total Receipts</span><strong style="font-size:17px;color:#15803d;">${formatPaise(rep.total_receipts_paise)}</strong></div>
      <div class="kpi-card" style="padding:10px;"><span>Cash</span><strong style="font-size:16px;">${formatPaise(rep.cash_paise)}</strong></div>
      <div class="kpi-card" style="padding:10px;"><span>PhonePe / UPI</span><strong style="font-size:16px;">${formatPaise(rep.phonepe_paise + rep.upi_paise)}</strong></div>
    `;

    const rows = (hist.items || []).map((tx) => {
      const timeStr = String(tx.created_at || "").slice(11, 19);
      let details = "";
      if (tx.tx_type === "work" && tx.lines?.length) {
        details = tx.lines.map((l) => `${l.service_snapshot} (${l.quantity})`).join(", ");
      } else if (tx.tx_type === "payment") {
        details = `${(tx.method || "").toUpperCase()} ${tx.reference || ""}`.trim();
      } else {
        details = tx.reason || "";
      }
      return `
        <tr>
          <td>${escapeHtml(timeStr)}</td>
          <td><code>${escapeHtml(tx.receipt_id)}</code></td>
          <td><strong>${escapeHtml(tx.customer_name)}</strong></td>
          <td>${escapeHtml(tx.tx_type.toUpperCase())}</td>
          <td>${escapeHtml(details)}</td>
          <td class="num ${tx.signed_amount_paise > 0 ? "bal-due" : "bal-paid"}">${formatPaise(tx.signed_amount_paise)}</td>
        </tr>
      `;
    });
    document.getElementById("daily-overview-tbody").innerHTML =
      rows.join("") || `<tr><td colspan="6" style="color:#64748b;">No transactions recorded for ${escapeHtml(state.businessDate)}. Click a customer name on the left to add work or payment.</td></tr>`;
  }

  async function loadCustomers(query = "") {
    const res = await api(`/api/customers?q=${encodeURIComponent(query)}`);
    customers = res.items || [];
    if (!state.selectedCustomerId && customers.length) {
      state.selectedCustomerId = customers[0].id;
    }
    const list = document.getElementById("cust-list");
    if (!customers.length) {
      list.innerHTML = '<div style="color:#64748b;font-size:13px;">No customers found. Click + New to add one.</div>';
      return;
    }
    list.innerHTML = customers
      .map((c) => {
        const bal = c.balance_paise;
        const balClass = bal > 0 ? "bal-due" : bal < 0 ? "bal-adv" : "bal-paid";
        const balText = bal > 0 ? `${formatPaise(bal)} due` : bal < 0 ? `${formatPaise(Math.abs(bal))} adv` : "Paid";
        return `
          <div class="customer-card ${c.id === state.selectedCustomerId ? "selected" : ""}" data-id="${c.id}">
            <div class="cust-main" data-id="${c.id}" title="Click name for Quick Data Entry Popup">
              <div class="cname">${escapeHtml(c.name)}</div>
              <div class="cphone">${escapeHtml(c.phone_display)}</div>
            </div>
            <div class="cust-right">
              <span class="${balClass}">${balText}</span>
              <button type="button" class="view-btn" data-id="${c.id}" title="View Customer Details & History">&#128065; View</button>
            </div>
          </div>
        `;
      })
      .join("");
  }

  async function loadSummary() {
    const cid = state.selectedCustomerId;
    const hasCust = Boolean(cid);
    ["btn-whatsapp", "btn-pdf-stmt", "btn-print-stmt", "btn-cust-history"].forEach((id) => {
      document.getElementById(id).disabled = !hasCust;
    });
    if (!cid) return;

    const cust = customers.find((c) => c.id === cid);
    document.getElementById("sum-cust-name").textContent = cust ? cust.name : "Customer";

    const sum = await api(`/api/customers/${cid}/summary?date=${encodeURIComponent(state.businessDate)}`);
    const closing = sum.closing_balance_paise;
    const totalClass = closing > 0 ? "due" : "paid";
    const totalLabel = closing > 0 ? "Pending Due" : closing < 0 ? "Advance Balance" : "Settled";
    const totalVal = closing < 0 ? formatPaise(Math.abs(closing)) : formatPaise(closing);
    const dayLabel = state.businessDate === localToday() ? "Today's" : state.businessDate;

    document.getElementById("summary-rows").innerHTML = `
      <div class="summary-row"><span>Previous Due</span><strong>${formatPaise(sum.previous_due_paise)}</strong></div>
      <div class="summary-row"><span>${escapeHtml(dayLabel)} Work</span><strong>${formatPaise(sum.today_work_paise)}</strong></div>
      <div class="summary-row"><span>Received (${escapeHtml(state.businessDate)})</span><strong style="color:#15803d;">${formatPaise(sum.today_payments_paise)}</strong></div>
      ${sum.today_adjustments_paise !== 0 ? `<div class="summary-row"><span>Adjustments</span><strong>${formatPaise(sum.today_adjustments_paise)}</strong></div>` : ""}
      <div class="summary-row total ${totalClass}"><span>${totalLabel}</span><span>${totalVal}</span></div>
    `;
  }

  async function refreshAllAfterMutation() {
    await Promise.all([
      loadCustomers(document.getElementById("cust-search").value),
      loadDailyOverview(),
      loadSummary(),
      refreshHomeHeader(state.businessDate),
    ]);
  }

  // Date selector bindings
  document.getElementById("ql-date").addEventListener("change", (e) => setBusinessDate(e.target.value));
  document.getElementById("ql-prev-day").addEventListener("click", () => setBusinessDate(shiftDate(state.businessDate, -1)));
  document.getElementById("ql-next-day").addEventListener("click", () => setBusinessDate(shiftDate(state.businessDate, 1)));
  document.getElementById("ql-today").addEventListener("click", () => setBusinessDate(localToday()));

  document.getElementById("cust-search").addEventListener("input", (e) => loadCustomers(e.target.value));

  document.getElementById("cust-list").addEventListener("click", async (e) => {
    const viewBtn = e.target.closest(".view-btn");
    const mainArea = e.target.closest(".cust-main");
    const card = e.target.closest(".customer-card");
    const cid = (viewBtn || mainArea || card)?.dataset?.id;
    if (!cid) return;

    state.selectedCustomerId = cid;
    document.querySelectorAll(".customer-card").forEach((el) => el.classList.toggle("selected", el.dataset.id === cid));
    await loadSummary();

    if (viewBtn) {
      await openCustomerDetailsPopup(cid, state, ctx, {
        onUpdated: refreshAllAfterMutation,
        onWhatsApp: async (targetCid) => openWhatsAppPreviewModal(targetCid, state, ctx),
      });
    } else {
      await openCustomerEntryPopup(cid, state, ctx, {
        onUpdated: refreshAllAfterMutation,
      });
    }
  });

  document.getElementById("btn-new-cust").addEventListener("click", () => {
    const body = openModal("New Customer", `
      <div class="form-row"><label>Customer Name</label><input class="input" id="nc-name" placeholder="e.g. Ramesh Kumar" /></div>
      <div class="form-row"><label>Phone Number (10 digits or +91)</label><input class="input" id="nc-phone" placeholder="9876543210" /></div>
      <div class="form-row"><label>Opening Balance (Rs, positive = due, negative = advance)</label><input class="input" id="nc-open" type="number" step="0.5" value="0" /></div>
      <div id="nc-dup-box" style="display:none;background:#fee2e2;color:#b91c1c;padding:10px;border-radius:8px;font-size:12px;"></div>
      <button class="btn btn-blue" id="nc-submit">Create Customer</button>
    `);
    let allowDup = false;
    body.querySelector("#nc-submit").addEventListener("click", async () => {
      try {
        const created = await api("/api/customers", {
          method: "POST",
          body: JSON.stringify({
            name: body.querySelector("#nc-name").value,
            phone: body.querySelector("#nc-phone").value,
            opening_balance_paise: rupeesToPaise(body.querySelector("#nc-open").value || "0"),
            allow_duplicate: allowDup,
          }),
        });
        state.selectedCustomerId = created.id;
        closeModal();
        showToast("Customer created", "success");
        await refreshAllAfterMutation();
      } catch (err) {
        if (err.status === 409) {
          allowDup = true;
          const box = body.querySelector("#nc-dup-box");
          box.style.display = "block";
          box.textContent = `${err.message}. Click Create Customer again only if you intentionally want a duplicate phone.`;
        } else {
          showToast(err.message, "error");
        }
      }
    });
  });

  document.getElementById("btn-whatsapp").addEventListener("click", async () => {
    try {
      await openWhatsAppPreviewModal(state.selectedCustomerId, state, ctx);
    } catch (err) {
      showToast(err.message, "error");
    }
  });
  document.getElementById("btn-pdf-stmt").addEventListener("click", () => {
    window.open(`/api/statements/${state.selectedCustomerId}/pdf`, "_blank");
  });
  document.getElementById("btn-print-stmt").addEventListener("click", () => {
    window.open(`/api/statements/${state.selectedCustomerId}/html`, "_blank");
  });
  document.getElementById("btn-cust-history").addEventListener("click", () => {
    navigate("history", { customerId: state.selectedCustomerId });
  });

  updateDateBadge();
  await Promise.all([loadCustomers(), loadDailyOverview()]);
  await Promise.all([loadSummary(), refreshHomeHeader(state.businessDate)]);
}
