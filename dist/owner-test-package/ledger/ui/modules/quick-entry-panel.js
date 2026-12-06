// Shared Quick Work & Payment Entry Panel (reused by Quick Ledger & Customer Data Entry Popup)

export function getCustomerDraftLines(state, cid) {
  if (!cid) return [];
  if (!state.draftsByCustomer[cid]) state.draftsByCustomer[cid] = [];
  return state.draftsByCustomer[cid];
}

export function getCustomerIdemKey(state, cid, newIdempotencyKey) {
  if (!cid) return newIdempotencyKey("work");
  if (!state.idemByCustomer[cid]) state.idemByCustomer[cid] = newIdempotencyKey("work");
  return state.idemByCustomer[cid];
}

export function resetCustomerIdemKey(state, cid, newIdempotencyKey) {
  if (cid) state.idemByCustomer[cid] = newIdempotencyKey("work");
}

export function renderQuickEntryPanel(container, opts) {
  const { customerId, customer, services, summary, state, ctx, onSaved, onClose, isPopup = false } = opts;
  const { api, formatPaise, rupeesToPaise, escapeHtml, showToast, openModal, closeModal, newIdempotencyKey, refreshHomeHeader, localToday } = ctx;

  let currentSummary = summary || { closing_balance_paise: 0, previous_due_paise: 0, today_work_paise: 0, today_payments_paise: 0 };
  let entryDate = state.businessDate || localToday();
  let payIdemKey = newIdempotencyKey("pay");

  container.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px;">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
        <strong style="color:#0b3d91;">Business Date:</strong>
        <input class="input" id="qe-date" type="date" value="${escapeHtml(entryDate)}" style="width:150px;font-weight:700;" />
      </div>
      <div style="display:flex;gap:6px;">
        <button type="button" class="btn btn-outline btn-sm" id="qe-add-custom">+ Custom Service</button>
        ${isPopup ? '<button type="button" class="btn btn-outline btn-sm" id="qe-close">Close</button>' : ""}
      </div>
    </div>

    <div class="service-tiles" id="qe-service-tiles">
      ${(services || [])
        .map(
          (s) => `
          <button type="button" class="service-tile" data-id="${s.id}">
            <strong>${escapeHtml(s.label)}</strong>
            <span>${formatPaise(s.rate_paise)}</span>
          </button>`
        )
        .join("")}
    </div>

    <div class="work-lines" id="qe-work-lines"></div>

    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin:12px 0;background:#eff6ff;padding:10px;border-radius:10px;border:1px solid #dbeafe;">
      <div><span style="font-size:11px;color:#475569;">Previous Balance</span><div style="font-weight:800;" id="qe-prev-bal">Rs 0</div></div>
      <div><span style="font-size:11px;color:#475569;">Current Work Total</span><div style="font-weight:800;color:#0b3d91;" id="qe-work-tot">Rs 0</div></div>
      <div><span style="font-size:11px;color:#475569;">Received Amount</span><div style="font-weight:800;color:#15803d;" id="qe-rec-amt">Rs 0</div></div>
      <div><span style="font-size:11px;color:#475569;">Projected Pending</span><div style="font-weight:800;color:#b91c1c;" id="qe-proj-bal">Rs 0</div></div>
    </div>

    <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px;">
      <button type="button" class="btn btn-outline btn-sm" id="qe-clear-work">Clear</button>
      <button type="button" class="btn btn-blue" id="qe-save-work" style="flex:1;" disabled>Save Work</button>
      <button type="button" class="btn btn-blue btn-sm" id="qe-add-amt">+ Add Amount</button>
      <button type="button" class="btn btn-red btn-sm" id="qe-minus-amt">- Minus Amount</button>
    </div>

    <div style="border-top:1px solid #e2e8f0;padding-top:10px;">
      <div style="font-size:12px;font-weight:700;color:#15803d;margin-bottom:6px;">Receive Payment</div>
      <div style="display:grid;grid-template-columns:1fr 120px 1fr auto;gap:8px;align-items:center;">
        <input class="input" id="qe-pay-amt" type="number" step="0.5" min="0" placeholder="Amount (Rs)" />
        <select class="input" id="qe-pay-method">
          <option value="cash">Cash</option>
          <option value="phonepe">PhonePe</option>
          <option value="upi">UPI</option>
        </select>
        <input class="input" id="qe-pay-ref" placeholder="Ref / note (optional)" />
        <button type="button" class="btn btn-green" id="qe-save-pay">Receive Payment</button>
      </div>
    </div>
  `;

  function getPayPaise() {
    const val = container.querySelector("#qe-pay-amt").value.trim();
    if (!val) return 0;
    try {
      return Math.max(0, rupeesToPaise(val));
    } catch {
      return 0;
    }
  }

  function updateProjection() {
    const lines = getCustomerDraftLines(state, customerId);
    const workTotal = lines.reduce((acc, l) => {
      const q = Number.isInteger(l.quantity) && l.quantity > 0 ? l.quantity : 0;
      const r = Number.isInteger(l.rate_paise) && l.rate_paise >= 0 ? l.rate_paise : 0;
      return acc + q * r;
    }, 0);
    const allValid = lines.length > 0 && lines.every((l) => Number.isInteger(l.quantity) && l.quantity > 0 && Number.isInteger(l.rate_paise) && l.rate_paise >= 0);
    const prevBal = Number(currentSummary.closing_balance_paise || 0);
    const payInputPaise = getPayPaise();
    const projected = prevBal + workTotal - payInputPaise;

    container.querySelector("#qe-prev-bal").textContent = prevBal < 0 ? `${formatPaise(Math.abs(prevBal))} adv` : formatPaise(prevBal);
    container.querySelector("#qe-work-tot").textContent = formatPaise(workTotal);
    container.querySelector("#qe-rec-amt").textContent = formatPaise(payInputPaise);

    const projEl = container.querySelector("#qe-proj-bal");
    projEl.textContent = projected < 0 ? `${formatPaise(Math.abs(projected))} adv` : formatPaise(projected);
    projEl.style.color = projected > 0 ? "#b91c1c" : projected < 0 ? "#1d4ed8" : "#15803d";

    container.querySelector("#qe-save-work").disabled = !customerId || !allValid || workTotal <= 0;
    container.querySelector("#qe-add-amt").disabled = !customerId;
    container.querySelector("#qe-minus-amt").disabled = !customerId;
    container.querySelector("#qe-save-pay").disabled = !customerId;
  }

  function renderLines() {
    const lines = getCustomerDraftLines(state, customerId);
    const box = container.querySelector("#qe-work-lines");
    if (!lines.length) {
      box.innerHTML = '<div style="color:#64748b;font-size:13px;">Click a service tile above to add work items.</div>';
      updateProjection();
      return;
    }
    box.innerHTML = lines
      .map((line, idx) => {
        const lineTotal = line.quantity * line.rate_paise;
        return `
          <div class="work-line" data-idx="${idx}">
            <input class="input line-label" value="${escapeHtml(line.service_snapshot)}" />
            <div class="qty-box">
              <button type="button" class="qty-dec">-</button>
              <input class="input line-qty" type="number" min="1" value="${line.quantity}" />
              <button type="button" class="qty-inc">+</button>
            </div>
            <input class="input line-rate" type="number" step="0.5" min="0" value="${(line.rate_paise / 100).toFixed(line.rate_paise % 100 ? 2 : 0)}" title="Rate in Rs" />
            <div class="line-total">${formatPaise(lineTotal)}</div>
            <button type="button" class="icon-btn line-del" title="Remove">✕</button>
          </div>
        `;
      })
      .join("");
    updateProjection();
  }

  container.querySelector("#qe-date").addEventListener("change", async (e) => {
    entryDate = e.target.value || localToday();
    state.businessDate = entryDate;
    if (customerId) {
      currentSummary = await api(`/api/customers/${customerId}/summary?date=${encodeURIComponent(entryDate)}`);
      updateProjection();
      refreshHomeHeader(entryDate);
    }
  });

  container.querySelector("#qe-service-tiles").addEventListener("click", (e) => {
    const tile = e.target.closest(".service-tile");
    if (!tile || !customerId) return;
    const svc = services.find((s) => s.id === tile.dataset.id);
    if (!svc) return;
    const lines = getCustomerDraftLines(state, customerId);
    const existing = lines.find((l) => l.service_id === svc.id && l.rate_paise === svc.rate_paise);
    if (existing) existing.quantity += 1;
    else lines.push({ service_id: svc.id, service_snapshot: svc.label, quantity: 1, rate_paise: svc.rate_paise });
    resetCustomerIdemKey(state, customerId, newIdempotencyKey);
    renderLines();
  });

  container.querySelector("#qe-add-custom").addEventListener("click", () => {
    if (!customerId) return;
    getCustomerDraftLines(state, customerId).push({ service_id: null, service_snapshot: "Custom Service", quantity: 1, rate_paise: 1000 });
    resetCustomerIdemKey(state, customerId, newIdempotencyKey);
    renderLines();
  });

  container.querySelector("#qe-clear-work").addEventListener("click", () => {
    if (customerId) state.draftsByCustomer[customerId] = [];
    renderLines();
  });

  container.querySelector("#qe-work-lines").addEventListener("click", (e) => {
    const row = e.target.closest(".work-line");
    if (!row) return;
    const lines = getCustomerDraftLines(state, customerId);
    const idx = Number(row.dataset.idx);
    if (e.target.classList.contains("qty-inc")) lines[idx].quantity += 1;
    else if (e.target.classList.contains("qty-dec")) lines[idx].quantity = Math.max(1, lines[idx].quantity - 1);
    else if (e.target.classList.contains("line-del")) lines.splice(idx, 1);
    else return;
    renderLines();
  });

  container.querySelector("#qe-work-lines").addEventListener("input", (e) => {
    const row = e.target.closest(".work-line");
    if (!row) return;
    const lines = getCustomerDraftLines(state, customerId);
    const idx = Number(row.dataset.idx);
    if (e.target.classList.contains("line-label")) {
      lines[idx].service_snapshot = e.target.value;
    } else if (e.target.classList.contains("line-qty")) {
      const raw = e.target.value.trim();
      const parsed = raw === "" ? 0 : Number.parseInt(raw, 10);
      lines[idx].quantity = Number.isInteger(parsed) && parsed > 0 ? parsed : 0;
      row.querySelector(".line-total").textContent = formatPaise(lines[idx].quantity * lines[idx].rate_paise);
      updateProjection();
    } else if (e.target.classList.contains("line-rate")) {
      const raw = e.target.value.trim();
      if (raw === "") {
        lines[idx].rate_paise = 0;
      } else {
        try {
          lines[idx].rate_paise = Math.max(0, rupeesToPaise(raw));
        } catch {
          return;
        }
      }
      row.querySelector(".line-total").textContent = formatPaise(lines[idx].quantity * lines[idx].rate_paise);
      updateProjection();
    }
  });

  container.querySelector("#qe-work-lines").addEventListener("change", (e) => {
    const row = e.target.closest(".work-line");
    if (!row) return;
    const lines = getCustomerDraftLines(state, customerId);
    const idx = Number(row.dataset.idx);
    if (e.target.classList.contains("line-label")) {
      lines[idx].service_snapshot = e.target.value.trim() || "Work";
      e.target.value = lines[idx].service_snapshot;
    } else if (e.target.classList.contains("line-qty")) {
      const parsed = Number.parseInt(e.target.value.trim(), 10);
      lines[idx].quantity = Number.isInteger(parsed) && parsed > 0 ? parsed : 1;
      e.target.value = String(lines[idx].quantity);
      row.querySelector(".line-total").textContent = formatPaise(lines[idx].quantity * lines[idx].rate_paise);
      updateProjection();
    } else if (e.target.classList.contains("line-rate")) {
      try {
        lines[idx].rate_paise = Math.max(0, rupeesToPaise(e.target.value));
      } catch {
        lines[idx].rate_paise = 0;
      }
      row.querySelector(".line-total").textContent = formatPaise(lines[idx].quantity * lines[idx].rate_paise);
      updateProjection();
    }
  });

  container.querySelector("#qe-pay-amt").addEventListener("input", updateProjection);

  container.querySelector("#qe-save-work").addEventListener("click", async () => {
    const lines = getCustomerDraftLines(state, customerId);
    if (!customerId || !lines.length) return;
    const isBackdated = entryDate !== localToday();
    let pin = "";
    if (isBackdated && state.homeData?.pin_configured) {
      pin = window.prompt(`Backdated work (${entryDate}). Enter Operator PIN:`) || "";
    }
    const btn = container.querySelector("#qe-save-work");
    btn.disabled = true;
    try {
      await api("/api/work", {
        method: "POST",
        body: JSON.stringify({
          customer_id: customerId,
          lines,
          business_date: entryDate,
          pin,
          idempotency_key: getCustomerIdemKey(state, customerId, newIdempotencyKey),
        }),
      });
      state.draftsByCustomer[customerId] = [];
      resetCustomerIdemKey(state, customerId, newIdempotencyKey);
      currentSummary = await api(`/api/customers/${customerId}/summary?date=${encodeURIComponent(entryDate)}`);
      renderLines();
      showToast(`Work saved (${entryDate})`, "success");
      await Promise.all([refreshHomeHeader(entryDate), onSaved(currentSummary)]);
    } catch (err) {
      showToast(err.message, "error");
      btn.disabled = false;
    }
  });

  container.querySelector("#qe-save-pay").addEventListener("click", async () => {
    const amtPaise = getPayPaise();
    if (!customerId || amtPaise <= 0) {
      showToast("Enter a positive payment amount", "error");
      return;
    }
    const isBackdated = entryDate !== localToday();
    let pin = "";
    if (isBackdated && state.homeData?.pin_configured) {
      pin = window.prompt(`Backdated payment (${entryDate}). Enter Operator PIN:`) || "";
    }
    try {
      await api("/api/payments", {
        method: "POST",
        body: JSON.stringify({
          customer_id: customerId,
          amount_paise: amtPaise,
          method: container.querySelector("#qe-pay-method").value,
          reference: container.querySelector("#qe-pay-ref").value,
          business_date: entryDate,
          pin,
          idempotency_key: payIdemKey,
        }),
      });
      payIdemKey = newIdempotencyKey("pay");
      container.querySelector("#qe-pay-amt").value = "";
      container.querySelector("#qe-pay-ref").value = "";
      currentSummary = await api(`/api/customers/${customerId}/summary?date=${encodeURIComponent(entryDate)}`);
      updateProjection();
      showToast(`Payment recorded (${entryDate})`, "success");
      await Promise.all([refreshHomeHeader(entryDate), onSaved(currentSummary)]);
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  function openAdjustmentPrompt(sign) {
    const label = sign > 0 ? "Add Amount (+)" : "Minus Amount (-)";
    const amtStr = window.prompt(`${label} in Rs:`);
    if (amtStr === null) return;
    const reason = window.prompt("Reason (required for audit trail):") || "";
    let pin = "";
    if (state.homeData?.pin_configured) pin = window.prompt("Operator PIN:") || "";
    (async () => {
      try {
        await api("/api/adjustments", {
          method: "POST",
          body: JSON.stringify({
            customer_id: customerId,
            signed_amount_paise: sign * rupeesToPaise(amtStr),
            reason,
            business_date: entryDate,
            pin,
            idempotency_key: newIdempotencyKey("adj"),
          }),
        });
        currentSummary = await api(`/api/customers/${customerId}/summary?date=${encodeURIComponent(entryDate)}`);
        updateProjection();
        showToast("Adjustment saved", "success");
        await Promise.all([refreshHomeHeader(entryDate), onSaved(currentSummary)]);
      } catch (err) {
        showToast(err.message, "error");
      }
    })();
  }

  container.querySelector("#qe-add-amt").addEventListener("click", () => openAdjustmentPrompt(1));
  container.querySelector("#qe-minus-amt").addEventListener("click", () => openAdjustmentPrompt(-1));
  if (isPopup && onClose) {
    container.querySelector("#qe-close").addEventListener("click", onClose);
  }

  renderLines();
}

export async function openCustomerEntryPopup(customerId, state, ctx, callbacks = {}) {
  const { api, escapeHtml, openModal, closeModal } = ctx;
  const body = openModal("Quick Data Entry", '<div class="loading-box">Loading customer entry...</div>', { wide: true });

  const bDate = state.businessDate || ctx.localToday();
  const [custRes, servicesRes, summary] = await Promise.all([
    api(`/api/customers?q=&include_archived=true&limit=5000`),
    api("/api/services"),
    api(`/api/customers/${customerId}/summary?date=${encodeURIComponent(bDate)}`),
  ]);
  const customer = (custRes.items || []).find((c) => c.id === customerId);
  document.getElementById("modal-title").textContent = customer
    ? `Quick Data Entry — ${customer.name} (${customer.phone_display})`
    : "Quick Data Entry";

  const panelHost = document.createElement("div");
  body.innerHTML = "";
  body.appendChild(panelHost);

  renderQuickEntryPanel(panelHost, {
    customerId,
    customer,
    services: servicesRes.items || [],
    summary,
    state,
    ctx,
    isPopup: true,
    onClose: closeModal,
    onSaved: async () => {
      if (callbacks.onUpdated) await callbacks.onUpdated();
    },
  });
}
