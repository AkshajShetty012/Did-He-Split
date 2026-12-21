"""Excel interface builder/reader for DidHeSplit.xlsx using openpyxl."""

import os
from typing import Any, Dict, List

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import config

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(color="FFFFFF", bold=True)
SUBHEADER_FILL = PatternFill("solid", fgColor="D9E1F2")
OK_FILL = PatternFill("solid", fgColor="C6EFCE")
OK_FONT = Font(color="006100", bold=True)
WARN_FILL = PatternFill("solid", fgColor="FFC7CE")
WARN_FONT = Font(color="9C0006", bold=True)
BOLD = Font(bold=True)


def _auto_fit(ws) -> None:
    for col_cells in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            if cell.value is not None:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 55)


def _style_header(ws, row: int, num_cols: int) -> None:
    for c in range(1, num_cols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")


def create_template(path: str = config.WORKBOOK_PATH) -> str:
    """Create a ready-to-demo DidHeSplit.xlsx workbook with sample data."""
    wb = Workbook()

    # --- Sheet 1: Setup ---
    ws1 = wb.active
    ws1.title = "1_Setup"
    ws1.append(["Field", "Value", "Notes"])
    _style_header(ws1, 1, 3)

    setup_rows = [
        ("Group Name", "Weekend Cafe Hangout", "Name of trip/party/dinner"),
        ("Members (comma-separated)", "Ravi, Neha, Aman, Priya", "Exact names used for splitting"),
        ("Receipt Image Path", "", "Paste path to receipt photo (e.g. C:\\receipts\\bill1.jpg)"),
        ("Paid By (default)", "Ravi", "Who paid the bill at the counter"),
        ("Amount Paid Override", "", "Leave blank to use extracted bill total"),
        (
            "Assignment Instructions",
            "Ravi had masala dosa and coffee. Neha had paneer wrap. Aman and Priya shared margherita pizza. Everyone shared garlic bread.",
            "Plain-English sentence(s) for AI item assignment",
        ),
        ("Currency", config.CURRENCY_SYMBOL, "Display symbol"),
        ("Tolerance", config.ROUNDING_TOLERANCE, "Allowed rounding difference for validation"),
    ]
    for row in setup_rows:
        ws1.append(list(row))

    ws1.append([])
    ws1.append(["Optional: Multiple Payers (leave blank if one person paid)"])
    ws1.cell(row=11, column=1).font = BOLD
    ws1.append(["Member", "Amount Paid"])
    _style_header(ws1, 12, 2)
    for m in ["Ravi", "Neha", "Aman", "Priya"]:
        ws1.append([m, 0])
    _auto_fit(ws1)

    # --- Sheet 2: Items ---
    ws2 = wb.create_sheet("2_Items")
    ws2.append(["Item Name", "Qty", "Unit Price", "Line Total", "Assigned To", "Notes"])
    _style_header(ws2, 1, 6)
    sample_items = [
        ("Masala Dosa", 1, 120.0, 120.0, "Ravi", "Sample"),
        ("Filter Coffee", 1, 60.0, 60.0, "Ravi", "Sample"),
        ("Paneer Wrap", 1, 180.0, 180.0, "Neha", "Sample"),
        ("Margherita Pizza", 1, 400.0, 400.0, "Aman, Priya", "Sample"),
        ("Garlic Bread", 1, 140.0, 140.0, "Ravi, Neha, Aman, Priya", "Sample"),
    ]
    for r in sample_items:
        ws2.append(list(r))

    # Summary block starts at row 20 (fixed well below items for easy reading)
    ws2.cell(row=20, column=1, value="BILL SUMMARY").font = BOLD
    summary_labels = [
        (21, "Items Subtotal", 900.0),
        (22, "Tax (GST)", 45.0),
        (23, "Service Charge", 90.0),
        (24, "Computed Total (Items+Tax+Svc)", 1035.0),
        (25, "Receipt Printed Total", 1035.0),
        (26, "Difference", 0.0),
        (27, "Validation Status", "OK"),
        (28, "Parser Used", "sample_data"),
    ]
    for row_idx, label, val in summary_labels:
        ws2.cell(row=row_idx, column=1, value=label).fill = SUBHEADER_FILL
        ws2.cell(row=row_idx, column=1).font = BOLD
        c = ws2.cell(row=row_idx, column=2, value=val)
        if label == "Validation Status":
            c.fill = OK_FILL
            c.font = OK_FONT
    _auto_fit(ws2)

    # --- Sheet 3: Balances ---
    ws3 = wb.create_sheet("3_Balances")
    ws3.append(
        [
            "Member",
            "Item Subtotal",
            "Tax Share",
            "Service Share",
            "Total Owed",
            "Amount Paid",
            "Net Balance (+ Receive / - Owe)",
        ]
    )
    _style_header(ws3, 1, 7)
    _auto_fit(ws3)

    # --- Sheet 4: Settlement ---
    ws4 = wb.create_sheet("4_Settlement")
    ws4.append(["From", "To", "Amount", "Paid? (Yes/No)"])
    _style_header(ws4, 1, 4)
    _auto_fit(ws4)

    # --- Sheet 5: EvalLog ---
    ws5 = wb.create_sheet("5_EvalLog")
    ws5.append(
        [
            "Receipt File",
            "Parser Used",
            "Manual Total",
            "Extracted Total",
            "Diff",
            "Validation Flag",
            "Correct? (Y/N)",
            "Notes",
        ]
    )
    _style_header(ws5, 1, 8)
    _auto_fit(ws5)

    wb.save(path)
    print(f"[EXCEL] Created template: {path}")
    return path


def read_setup(path: str = config.WORKBOOK_PATH) -> Dict[str, Any]:
    wb = load_workbook(path, data_only=True)
    ws = wb["1_Setup"]
    kv = {}
    for r in range(2, 10):
        key = ws.cell(row=r, column=1).value
        val = ws.cell(row=r, column=2).value
        if key:
            kv[str(key).strip()] = val

    members_raw = str(kv.get("Members (comma-separated)") or "")
    members = [m.strip() for m in members_raw.split(",") if m.strip()]

    multi_payers: Dict[str, float] = {}
    for r in range(13, ws.max_row + 1):
        name = ws.cell(row=r, column=1).value
        amt = ws.cell(row=r, column=2).value
        if name and amt is not None:
            try:
                famt = float(amt)
                if famt > 0:
                    multi_payers[str(name).strip()] = famt
            except (TypeError, ValueError):
                pass

    return {
        "group_name": str(kv.get("Group Name") or ""),
        "members": members,
        "image_path": str(kv.get("Receipt Image Path") or "").strip(),
        "paid_by_default": str(kv.get("Paid By (default)") or "").strip(),
        "amount_paid_override": kv.get("Amount Paid Override"),
        "assignment_instructions": str(kv.get("Assignment Instructions") or "").strip(),
        "multi_payers": multi_payers,
    }


def write_extracted_bill(bill: Dict[str, Any], path: str = config.WORKBOOK_PATH) -> None:
    wb = load_workbook(path)
    ws = wb["2_Items"]
    # Clear item rows 2..19
    for r in range(2, 20):
        for c in range(1, 7):
            ws.cell(row=r, column=c, value=None)

    for idx, item in enumerate(bill["items"][:18], start=2):
        ws.cell(row=idx, column=1, value=item["name"])
        ws.cell(row=idx, column=2, value=item["qty"])
        ws.cell(row=idx, column=3, value=item["unit_price"])
        ws.cell(row=idx, column=4, value=item["line_total"])
        ws.cell(row=idx, column=5, value=item.get("assigned_to", ""))
        ws.cell(row=idx, column=6, value="")

    summary = [
        (21, bill["subtotal"]),
        (22, bill["tax"]),
        (23, bill["service_charge"]),
        (24, bill["computed_total"]),
        (25, bill["total"]),
        (26, bill["difference"]),
        (27, bill["validation_status"]),
        (28, bill["parser_used"]),
    ]
    for r, val in summary:
        cell = ws.cell(row=r, column=2, value=val)
        if r == 27:
            if val == "OK":
                cell.fill = OK_FILL
                cell.font = OK_FONT
            else:
                cell.fill = WARN_FILL
                cell.font = WARN_FONT
    _auto_fit(ws)
    wb.save(path)


def read_items_and_totals(path: str = config.WORKBOOK_PATH) -> Dict[str, Any]:
    wb = load_workbook(path, data_only=True)
    ws = wb["2_Items"]
    items: List[Dict[str, Any]] = []
    for r in range(2, 20):
        name = ws.cell(row=r, column=1).value
        if not name:
            continue
        qty = float(ws.cell(row=r, column=2).value or 1)
        unit_price = float(ws.cell(row=r, column=3).value or 0)
        line_total = float(ws.cell(row=r, column=4).value or (qty * unit_price))
        assigned = str(ws.cell(row=r, column=5).value or "").strip()
        items.append(
            {
                "name": str(name).strip(),
                "qty": qty,
                "unit_price": unit_price,
                "line_total": line_total,
                "assigned_to": assigned,
            }
        )

    tax = float(ws.cell(row=22, column=2).value or 0)
    service_charge = float(ws.cell(row=23, column=2).value or 0)
    total = float(ws.cell(row=25, column=2).value or 0)
    return {
        "items": items,
        "tax": tax,
        "service_charge": service_charge,
        "total": total,
    }


def write_item_assignments(items: List[Dict[str, Any]], path: str = config.WORKBOOK_PATH) -> None:
    wb = load_workbook(path)
    ws = wb["2_Items"]
    for idx, item in enumerate(items[:18], start=2):
        ws.cell(row=idx, column=5, value=item.get("assigned_to", ""))
    _auto_fit(ws)
    wb.save(path)


def read_settled_payments(path: str = config.WORKBOOK_PATH) -> List[Dict[str, Any]]:
    wb = load_workbook(path, data_only=True)
    ws = wb["4_Settlement"]
    settled: List[Dict[str, Any]] = []
    for r in range(2, ws.max_row + 1):
        frm = ws.cell(row=r, column=1).value
        to = ws.cell(row=r, column=2).value
        amt = ws.cell(row=r, column=3).value
        paid = str(ws.cell(row=r, column=4).value or "").strip().lower()
        if frm and to and amt is not None and paid in ("yes", "y", "true", "done", "1"):
            settled.append({"from": str(frm).strip(), "to": str(to).strip(), "amount": float(amt)})
    return settled


def write_balances_and_settlement(
    balance_rows: List[Dict[str, Any]],
    transfers: List[Dict[str, Any]],
    warnings: List[str],
    path: str = config.WORKBOOK_PATH,
) -> None:
    wb = load_workbook(path)

    ws3 = wb["3_Balances"]
    for r in range(2, ws3.max_row + 1):
        for c in range(1, 8):
            ws3.cell(row=r, column=c, value=None)

    for idx, row in enumerate(balance_rows, start=2):
        ws3.cell(row=idx, column=1, value=row["member"])
        ws3.cell(row=idx, column=2, value=row["subtotal"])
        ws3.cell(row=idx, column=3, value=row["tax_share"])
        ws3.cell(row=idx, column=4, value=row["service_share"])
        ws3.cell(row=idx, column=5, value=row["total_owed"])
        ws3.cell(row=idx, column=6, value=row["paid"])
        net_cell = ws3.cell(row=idx, column=7, value=row["net_balance"])
        if row["net_balance"] > 0.01:
            net_cell.fill = OK_FILL
            net_cell.font = OK_FONT
        elif row["net_balance"] < -0.01:
            net_cell.fill = WARN_FILL
            net_cell.font = WARN_FONT

    if warnings:
        warn_row = len(balance_rows) + 4
        ws3.cell(row=warn_row, column=1, value="WARNINGS").font = WARN_FONT
        for i, w in enumerate(warnings, start=1):
            ws3.cell(row=warn_row + i, column=1, value=w)
    _auto_fit(ws3)

    ws4 = wb["4_Settlement"]
    for r in range(2, ws4.max_row + 1):
        for c in range(1, 5):
            ws4.cell(row=r, column=c, value=None)

    open_total = 0.0
    for idx, t in enumerate(transfers, start=2):
        ws4.cell(row=idx, column=1, value=t["from"])
        ws4.cell(row=idx, column=2, value=t["to"])
        ws4.cell(row=idx, column=3, value=t["amount"])
        pcell = ws4.cell(row=idx, column=4, value=t["paid"])
        if t["paid"] == "Yes":
            pcell.fill = OK_FILL
            pcell.font = OK_FONT
        else:
            open_total += float(t["amount"])

    summary_row = len(transfers) + 3
    ws4.cell(row=summary_row, column=1, value="Remaining Unsettled Total").font = BOLD
    ws4.cell(row=summary_row, column=3, value=round(open_total, 2)).font = BOLD
    status_cell = ws4.cell(
        row=summary_row,
        column=4,
        value="SETTLED" if open_total <= 0.01 else "PENDING",
    )
    if open_total <= 0.01:
        status_cell.fill = OK_FILL
        status_cell.font = OK_FONT
    else:
        status_cell.fill = WARN_FILL
        status_cell.font = WARN_FONT
    _auto_fit(ws4)
    wb.save(path)


def append_eval_log(
    receipt_file: str,
    bill: Dict[str, Any],
    manual_total: str = "",
    path: str = config.WORKBOOK_PATH,
) -> None:
    if not os.path.exists(path):
        return
    wb = load_workbook(path)
    ws = wb["5_EvalLog"]
    ws.append(
        [
            os.path.basename(receipt_file),
            bill["parser_used"],
            manual_total,
            bill["total"],
            bill["difference"],
            bill["validation_status"],
            "",
            "",
        ]
    )
    _auto_fit(ws)
    wb.save(path)
