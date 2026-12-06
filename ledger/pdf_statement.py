"""Pure-Python PDF 1.4 account statement and HTML print view generator (F09).

Generates Account Statements (explicitly labeled NOT a tax invoice).
"""

from __future__ import annotations

import html
from typing import Any

from .accounting import format_paise


def _pdf_escape(text: str) -> str:
    ascii_safe = text.encode("latin-1", "replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _rs2(paise: int) -> str:
    """Integer paise -> 'Rs 1234.50' / '-Rs 5.00' (always two decimals)."""
    n = int(paise or 0)
    rupees, rem = divmod(abs(n), 100)
    return f"{'-' if n < 0 else ''}Rs {rupees}.{rem:02d}"


def _num2(paise: int) -> str:
    rupees, rem = divmod(abs(int(paise or 0)), 100)
    return f"{'-' if int(paise or 0) < 0 else ''}{rupees}.{rem:02d}"


def generate_statement_pdf(statement: dict[str, Any]) -> bytes:
    """Build a valid multi-page A4 PDF 1.4 document without external dependencies."""
    cust = statement["customer"]
    entries = statement["entries"]

    lines: list[tuple[str, int, bool]] = [
        (f"{statement['shop_name']} - ACCOUNT STATEMENT" if statement.get("shop_name") else "ACCOUNT STATEMENT", 14, True),
        ("Note: Account Statement only (Not a Tax Invoice)", 9, False),
        (f"Customer: {cust['name']}  |  Phone: {cust['phone_masked']}", 10, True),
        (f"Period: {statement['start_date']} to {statement['end_date']}", 10, False),
        (f"Opening Balance: {_rs2(statement['period_opening_paise'])}", 10, True),
        ("-" * 86, 9, False),
        ("Date & Time      Receipt        Type     Details                  Amount         Balance", 8, True),
        ("-" * 86, 9, False),
    ]

    for tx in entries:
        b_date = str(tx["business_date"])
        tx_time = str(tx.get("created_at") or "")[11:16]
        dt_col = f"{b_date} {tx_time}".strip().ljust(16)
        rcp = str(tx["receipt_id"])[:14].ljust(14)
        tx_type = str(tx["tx_type"]).upper()[:8].ljust(8)
        sub_rows: list[str] = []
        work_lines = tx.get("lines") or []
        if tx["tx_type"] == "work" and work_lines:
            item_descs = [
                (f"{l['service_snapshot']} {l['quantity']}x{_num2(int(l['rate_paise']))}", int(l.get("line_total_paise") or 0))
                for l in work_lines
            ]
            if len(item_descs) == 1:
                desc = item_descs[0][0]
            else:
                desc = f"Work: {len(item_descs)} items"
                sub_rows = [
                    f"{'':16} {'':14} {'':8} {('- ' + d)[:22].ljust(22)} {_num2(t).rjust(10)}"
                    for d, t in item_descs
                ]
        elif tx["tx_type"] == "payment":
            desc = f"{(tx.get('method') or '').upper()} {tx.get('reference') or ''}".strip()
        else:
            amt_sign = "+" if int(tx["signed_amount_paise"]) >= 0 else "-"
            desc = f"{amt_sign} {tx.get('reason') or tx['tx_type']}"
        desc_col = desc[:22].ljust(22)
        amt_col = _rs2(int(tx["signed_amount_paise"])).rjust(12)
        bal_col = _rs2(int(tx["running_balance_paise"])).rjust(12)
        lines.append((f"{dt_col} {rcp} {tx_type} {desc_col} {amt_col} {bal_col}", 8, False))
        for sr in sub_rows:
            lines.append((sr, 8, False))

    lines.append(("-" * 82, 9, False))
    closing = int(statement["closing_balance_paise"])
    if closing > 0:
        closing_label = f"Closing Balance Due: {_rs2(closing)}"
    elif closing < 0:
        closing_label = f"Closing Advance Balance: {_rs2(abs(closing))}"
    else:
        closing_label = "Closing Balance: Settled (Rs 0.00)"
    lines.append((closing_label, 12, True))

    # Paginate 48 lines per A4 page
    per_page = 48
    pages = [lines[i : i + per_page] for i in range(0, len(lines), per_page)] or [[]]

    objects: list[bytes] = []

    # 1: Catalog, 2: Pages, 3: Courier Regular, 4: Courier Bold
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    page_obj_nums = []
    next_obj_num = 5
    page_entries = []

    for page_lines in pages:
        content_num = next_obj_num
        page_num = next_obj_num + 1
        next_obj_num += 2
        page_obj_nums.append(page_num)

        stream_cmds = [
            "0.04 0.24 0.57 rg",
            "36 792 523 26 re f",
            "1 1 1 rg",
            "BT /F2 12 Tf 44 800 Td (" + _pdf_escape(f"{statement['shop_name']} - Smart Customer Ledger" if statement.get("shop_name") else "Smart Customer Ledger") + ") Tj ET",
            "0.08 0.12 0.18 rg",
        ]
        y = 770
        for text, size, bold in page_lines:
            font = "/F2" if bold else "/F1"
            stream_cmds.append(f"BT {font} {size} Tf 36 {y} Td ({_pdf_escape(text)}) Tj ET")
            y -= 14

        stream_bytes = "\n".join(stream_cmds).encode("latin-1", "replace")
        content_obj = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_obj = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_num} 0 R >>"
        ).encode("ascii")
        page_entries.append((content_num, content_obj, page_num, page_obj))

    kids_str = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objects.append(f"<< /Type /Pages /Kids [ {kids_str} ] /Count {len(page_obj_nums)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold >>")

    for _, content_obj, _, page_obj in page_entries:
        objects.append(content_obj)
        objects.append(page_obj)

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def generate_statement_html(statement: dict[str, Any]) -> str:
    """Build printable HTML account statement."""
    cust = statement["customer"]
    rows_html = []
    for tx in statement["entries"]:
        if tx["tx_type"] == "work" and tx.get("lines"):
            desc = ", ".join(
                f"{html.escape(str(l['service_snapshot']))} ({l['quantity']} x {format_paise(int(l['rate_paise']))})"
                for l in tx["lines"]
            )
        elif tx["tx_type"] == "payment":
            desc = f"{html.escape(str(tx.get('method') or '').upper())} {html.escape(str(tx.get('reference') or ''))}".strip()
        else:
            desc = html.escape(str(tx.get("reason") or tx["tx_type"]))

        tx_time = str(tx.get("created_at") or "")[11:19]
        rows_html.append(
            f"<tr>"
            f"<td>{html.escape(str(tx['business_date']))} <small style='color:#64748b;'>{html.escape(tx_time)}</small></td>"
            f"<td>{html.escape(str(tx['receipt_id']))}</td>"
            f"<td>{html.escape(str(tx['tx_type']).upper())}</td>"
            f"<td>{desc}</td>"
            f"<td class='num'>{format_paise(int(tx['signed_amount_paise']))}</td>"
            f"<td class='num'>{format_paise(int(tx['running_balance_paise']))}</td>"
            f"</tr>"
        )

    closing = int(statement["closing_balance_paise"])
    closing_text = (
        f"Closing Balance Due: {format_paise(closing)}"
        if closing > 0
        else (f"Advance Balance: {format_paise(abs(closing))}" if closing < 0 else "Balance Settled: Rs 0")
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Account Statement - {html.escape(cust['name'])}</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; margin: 28px; }}
  .hdr {{ background: #0b3d91; color: #fff; padding: 16px 20px; border-radius: 8px; display: flex; justify-content: space-between; align-items: center; }}
  .meta {{ margin: 16px 0; display: flex; justify-content: space-between; font-size: 14px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 13px; }}
  th, td {{ border-bottom: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }}
  th {{ background: #eff6ff; color: #0b3d91; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .closing {{ margin-top: 18px; font-size: 16px; font-weight: 700; text-align: right; color: #0b3d91; }}
  @media print {{ .no-print {{ display: none; }} body {{ margin: 10px; }} }}
</style>
</head>
<body>
  <div class="hdr">
    <div>
      <div style="font-size:18px;font-weight:700;">{html.escape(statement['shop_name'])}</div>
      <div style="font-size:12px;opacity:0.9;">Account Statement (Not a Tax Invoice)</div>
    </div>
    <button class="no-print" onclick="window.print()" style="padding:8px 14px;border:0;border-radius:6px;background:#fff;color:#0b3d91;font-weight:700;cursor:pointer;">Print Statement</button>
  </div>
  <div class="meta">
    <div><strong>Customer:</strong> {html.escape(cust['name'])} ({html.escape(cust['phone_masked'])})</div>
    <div><strong>Period:</strong> {html.escape(statement['start_date'])} to {html.escape(statement['end_date'])}</div>
    <div><strong>Opening:</strong> {format_paise(int(statement['period_opening_paise']))}</div>
  </div>
  <table>
    <thead><tr><th>Date &amp; Time</th><th>Receipt</th><th>Type</th><th>Details</th><th class="num">Amount</th><th class="num">Balance</th></tr></thead>
    <tbody>{''.join(rows_html) if rows_html else '<tr><td colspan="6">No transactions in selected period.</td></tr>'}</tbody>
  </table>
  <div class="closing">{html.escape(closing_text)}</div>
</body>
</html>"""
