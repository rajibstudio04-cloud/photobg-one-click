// High-resolution local HTML5 Canvas Colour Account Statement generator (PNG/JPG)
// Customer-facing only: no operator instructions, no promotional text.

function formatInr2(paise) {
  const n = Number(paise || 0);
  const sign = n < 0 ? "-" : "";
  const abs = Math.abs(Math.round(n));
  const rs = Math.floor(abs / 100);
  const rem = abs % 100;
  return `${sign}\u20B9${rs}.${String(rem).padStart(2, "0")}`;
}

function formatMethodLabel(method) {
  const m = String(method || "").toLowerCase();
  if (m === "phonepe") return "PhonePe";
  if (m === "upi") return "UPI";
  if (m === "cash") return "Cash";
  return m ? m.toUpperCase() : "Payment";
}

function buildDisplayRows(stmt) {
  const txs = stmt.transactions || [];
  const rows = [];

  for (const tx of txs) {
    if (tx.tx_type === "work" && tx.lines?.length) {
      for (const line of tx.lines) {
        rows.push({
          label: String(line.service_snapshot || "Work"),
          qty: String(line.quantity),
          rate: formatInr2(line.rate_paise),
          amount: formatInr2(line.line_total_paise),
          color: "#0b3d91", // blue for charges
        });
      }
    } else if (tx.tx_type === "payment") {
      const m = formatMethodLabel(tx.method);
      const ref = tx.reference ? ` (${tx.reference})` : "";
      rows.push({
        label: `Payment \u2014 ${m}${ref}`,
        qty: "-",
        rate: "-",
        amount: formatInr2(tx.signed_amount_paise),
        color: "#15803d", // green for payments
      });
    } else {
      const amt = Number(tx.signed_amount_paise || 0);
      const reason = String(tx.reason || "").trim() || (tx.tx_type === "reversal" ? "Reversal" : "Adjustment");
      const prefix = tx.tx_type === "reversal" ? "Reversal" : amt >= 0 ? "Add Amount" : "Minus Amount";
      rows.push({
        label: `${prefix}: ${reason}`,
        qty: "-",
        rate: "-",
        amount: formatInr2(amt),
        color: amt >= 0 ? "#0b3d91" : "#15803d",
      });
    }
  }
  return rows;
}

export function renderColourStatementCanvas(stmt) {
  const rows = buildDisplayRows(stmt);
  const rowHeight = 32;
  const tableRowCount = Math.max(1, rows.length);
  const summaryRows = 7;
  const summaryRowH = 26;
  const width = 760;
  const height = 228 + tableRowCount * rowHeight + 18 + summaryRows * summaryRowH + 56;

  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");

  // White card background
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, width, height);

  // Compact Premium Blue Header
  const grad = ctx.createLinearGradient(0, 0, width, 0);
  grad.addColorStop(0, "#0b3d91");
  grad.addColorStop(1, "#1d4ed8");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, width, 90);

  ctx.fillStyle = "#ffffff";
  ctx.font = "bold 24px 'Segoe UI', Arial, sans-serif";
  ctx.fillText(String(stmt.shop_name || ""), 24, 38);

  ctx.fillStyle = "#dbeafe";
  ctx.font = "600 13px 'Segoe UI', Arial, sans-serif";
  ctx.fillText("DAILY ACCOUNT STATEMENT", 24, 64);

  ctx.textAlign = "right";
  ctx.fillStyle = "#ffffff";
  ctx.font = "bold 16px 'Segoe UI', Arial, sans-serif";
  ctx.fillText(`Date: ${stmt.business_date}`, width - 24, 42);
  ctx.textAlign = "left";

  // Customer info bar
  ctx.fillStyle = "#eff6ff";
  ctx.fillRect(20, 102, width - 40, 52);
  ctx.strokeStyle = "#bfdbfe";
  ctx.lineWidth = 1.5;
  ctx.strokeRect(20, 102, width - 40, 52);

  ctx.fillStyle = "#0f172a";
  ctx.font = "bold 18px 'Segoe UI', Arial, sans-serif";
  ctx.fillText(String(stmt.customer_name || ""), 34, 126);
  ctx.fillStyle = "#475569";
  ctx.font = "14px 'Segoe UI', Arial, sans-serif";
  ctx.fillText(`Mobile: ${stmt.phone_display || ""}`, 34, 145);

  // Transaction Table Header
  let y = 168;
  ctx.fillStyle = "#0b3d91";
  ctx.fillRect(20, y, width - 40, 32);
  ctx.fillStyle = "#ffffff";
  ctx.font = "bold 13px 'Segoe UI', Arial, sans-serif";
  ctx.fillText("Service / Description", 34, y + 21);
  ctx.textAlign = "right";
  ctx.fillText("Qty", 450, y + 21);
  ctx.fillText("Rate", 580, y + 21);
  ctx.fillText("Amount", width - 34, y + 21);
  ctx.textAlign = "left";
  y += 32;

  if (!rows.length) {
    ctx.fillStyle = "#f8fafc";
    ctx.fillRect(20, y, width - 40, rowHeight);
    ctx.fillStyle = "#64748b";
    ctx.font = "13px 'Segoe UI', Arial, sans-serif";
    ctx.fillText("No transactions recorded for this business date.", 34, y + 21);
    y += rowHeight;
  } else {
    rows.forEach((r, idx) => {
      ctx.fillStyle = idx % 2 === 0 ? "#ffffff" : "#f8fafc";
      ctx.fillRect(20, y, width - 40, rowHeight);
      ctx.strokeStyle = "#e2e8f0";
      ctx.beginPath();
      ctx.moveTo(20, y + rowHeight);
      ctx.lineTo(width - 20, y + rowHeight);
      ctx.stroke();

      ctx.fillStyle = "#0f172a";
      ctx.font = "600 14px 'Segoe UI', Arial, sans-serif";
      ctx.fillText(r.label.slice(0, 44), 34, y + 21);
      ctx.textAlign = "right";
      ctx.fillStyle = "#334155";
      ctx.fillText(r.qty, 450, y + 21);
      ctx.fillText(r.rate, 580, y + 21);
      ctx.fillStyle = r.color;
      ctx.font = "bold 14px 'Segoe UI', Arial, sans-serif";
      ctx.fillText(r.amount, width - 34, y + 21);
      ctx.textAlign = "left";
      y += rowHeight;
    });
  }

  // Clear Account Summary Box
  y += 14;
  const boxX = 20;
  const boxW = width - 40;
  const boxH = summaryRows * summaryRowH + 18;
  ctx.fillStyle = "#f8fafc";
  ctx.fillRect(boxX, y, boxW, boxH);
  ctx.strokeStyle = "#cbd5e1";
  ctx.lineWidth = 1.5;
  ctx.strokeRect(boxX, y, boxW, boxH);

  const closing = Number(stmt.closing_balance_paise || 0);
  const finalLabel = closing > 0 ? "Final Pending Due" : closing < 0 ? "Advance Balance" : "Settled Balance";
  const finalValue = formatInr2(closing < 0 ? Math.abs(closing) : closing);
  const finalColor = closing > 0 ? "#b91c1c" : closing < 0 ? "#1d4ed8" : "#15803d";

  const summaryItems = [
    { label: "Previous Due", value: formatInr2(stmt.previous_due_paise), color: "#0f172a", bold: false },
    { label: "Today's Work", value: formatInr2(stmt.today_work_paise), color: "#0b3d91", bold: false },
    { label: "Additional Amount", value: formatInr2(stmt.add_amount_paise || 0), color: "#0b3d91", bold: false },
    { label: "Deductions", value: formatInr2(-(stmt.minus_amount_paise || 0)), color: "#15803d", bold: false },
    { label: "Total Payable", value: formatInr2(stmt.total_payable_paise ?? 0), color: "#0b3d91", bold: true },
    { label: "Payment Received", value: formatInr2(-(stmt.today_payments_paise || 0)), color: "#15803d", bold: true },
    { label: finalLabel, value: finalValue, color: finalColor, bold: true, highlight: true },
  ];

  let sy = y + 20;
  for (const item of summaryItems) {
    if (item.highlight) {
      ctx.fillStyle = closing > 0 ? "#fee2e2" : closing < 0 ? "#dbeafe" : "#dcfce7";
      ctx.fillRect(boxX + 6, sy - 17, boxW - 12, 25);
    }
    ctx.fillStyle = item.highlight ? item.color : "#334155";
    ctx.font = item.bold ? "bold 15px 'Segoe UI', Arial, sans-serif" : "600 14px 'Segoe UI', Arial, sans-serif";
    ctx.fillText(item.label, boxX + 14, sy);
    ctx.textAlign = "right";
    ctx.fillStyle = item.color;
    ctx.font = item.bold ? "bold 16px 'Segoe UI', Arial, sans-serif" : "600 14px 'Segoe UI', Arial, sans-serif";
    ctx.fillText(item.value, boxX + boxW - 14, sy);
    ctx.textAlign = "left";
    sy += summaryRowH;
  }

  y += boxH + 18;
  ctx.fillStyle = "#64748b";
  ctx.font = "12px 'Segoe UI', Arial, sans-serif";
  ctx.fillText("Thank you for your business.", 20, y);

  return canvas;
}
