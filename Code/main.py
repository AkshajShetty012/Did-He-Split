"""Did-He-Split CLI runner (also easy to call from UiPath Studio).

Usage:
  python Code/main.py init                 # Create DidHeSplit.xlsx template with sample data
  python Code/main.py scan [image_path]    # Preprocess -> Tesseract OCR -> LLM JSON -> 2_Items
  python Code/main.py settle               # Assign items -> proportional tax -> min transfers
  python Code/main.py run [image_path]     # Full pipeline: scan (if image given) + settle
"""

import json
import os
import sys

# Ensure Code/ imports work regardless of current working directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import assign_and_settle
import config
import excel_io
import ocr_extract
import preprocess


def cmd_init() -> None:
    path = excel_io.create_template(config.WORKBOOK_PATH)
    print(f"[DONE] Template ready at: {path}")


def cmd_scan(image_path: str = None) -> None:
    if not os.path.exists(config.WORKBOOK_PATH):
        excel_io.create_template(config.WORKBOOK_PATH)

    setup = excel_io.read_setup(config.WORKBOOK_PATH)
    img_path = image_path or setup["image_path"]
    if not img_path:
        print("[ERROR] No receipt image path provided (pass it on CLI or fill 1_Setup).")
        sys.exit(1)

    print(f"[INFO] LLM provider: {config.detect_llm_provider()}")
    cleaned_path = preprocess.preprocess_receipt(img_path)
    raw_text = ocr_extract.run_tesseract_ocr(cleaned_path)
    ocr_file = ocr_extract.save_ocr_debug_text(raw_text, img_path)
    print(f"[OCR] Saved raw OCR text: {ocr_file}")

    bill = ocr_extract.extract_bill_from_text(raw_text)
    json_path = os.path.join(
        config.OUTPUT_DIR,
        f"{os.path.splitext(os.path.basename(img_path))[0]}_bill.json",
    )
    os.makedirs(config.OUTPUT_DIR, exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(bill, f, indent=2)

    excel_io.write_extracted_bill(bill, config.WORKBOOK_PATH)
    excel_io.append_eval_log(img_path, bill, path=config.WORKBOOK_PATH)

    print(
        f"[SCAN] Extracted {len(bill['items'])} items | "
        f"Computed: {bill['computed_total']:.2f} | "
        f"Printed Total: {bill['total']:.2f} | "
        f"Status: {bill['validation_status']} | "
        f"Parser: {bill['parser_used']}"
    )


def cmd_settle() -> None:
    if not os.path.exists(config.WORKBOOK_PATH):
        print("[ERROR] DidHeSplit.xlsx not found. Run 'init' first.")
        sys.exit(1)

    setup = excel_io.read_setup(config.WORKBOOK_PATH)
    bill_data = excel_io.read_items_and_totals(config.WORKBOOK_PATH)
    members = setup["members"]
    if not members:
        print("[ERROR] No members listed in 1_Setup.")
        sys.exit(1)

    # Step 1: Natural-language assignment if provided
    items = bill_data["items"]
    if setup["assignment_instructions"]:
        items, method = assign_and_settle.assign_items_from_text(
            items, members, setup["assignment_instructions"]
        )
        excel_io.write_item_assignments(items, config.WORKBOOK_PATH)
        print(f"[ASSIGN] Updated item assignments using: {method}")

    # Step 2: Determine who paid what
    paid_by = dict(setup["multi_payers"])
    if not paid_by:
        payer = setup["paid_by_default"] or members[0]
        override = setup["amount_paid_override"]
        total_paid = float(override) if override not in (None, "") else float(bill_data["total"])
        paid_by = {payer: total_paid}

    # Step 3: Compute proportional balances
    balances, warnings = assign_and_settle.compute_balances(
        items=items,
        members=members,
        paid_by=paid_by,
        tax=bill_data["tax"],
        service_charge=bill_data["service_charge"],
    )

    # Step 4: Respect transfers already marked Paid? = Yes
    settled_payments = excel_io.read_settled_payments(config.WORKBOOK_PATH)
    transfers = assign_and_settle.compute_min_transfers(balances, settled_payments)

    excel_io.write_balances_and_settlement(balances, transfers, warnings, config.WORKBOOK_PATH)

    print(f"[SETTLE] Calculated balances for {len(members)} members:")
    for r in balances:
        print(
            f"  - {r['member']}: owed {r['total_owed']:.2f} "
            f"(items {r['subtotal']:.2f}, tax {r['tax_share']:.2f}, svc {r['service_share']:.2f}), "
            f"paid {r['paid']:.2f}, net {r['net_balance']:+.2f}"
        )
    print(f"[SETTLE] Transfers ({len(transfers)}):")
    for t in transfers:
        print(f"  - {t['from']} -> {t['to']}: {t['amount']:.2f} [Paid: {t['paid']}]")
    if warnings:
        print("[WARNINGS]")
        for w in warnings:
            print(f"  - {w}")


def cmd_run(image_path: str = None) -> None:
    if not os.path.exists(config.WORKBOOK_PATH):
        excel_io.create_template(config.WORKBOOK_PATH)
    setup = excel_io.read_setup(config.WORKBOOK_PATH)
    target_img = image_path or setup["image_path"]
    if target_img:
        cmd_scan(target_img)
    cmd_settle()


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)
    cmd = sys.argv[1].lower()
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    try:
        if cmd == "init":
            cmd_init()
        elif cmd == "scan":
            cmd_scan(arg)
        elif cmd == "settle":
            cmd_settle()
        elif cmd == "run":
            cmd_run(arg)
        else:
            print(f"[ERROR] Unknown command: {cmd}\n{__doc__}")
            sys.exit(1)
    except PermissionError:
        print(
            "[ERROR] Cannot save DidHeSplit.xlsx because it is open in Excel (or locked by OneDrive).\n"
            "        Please close DidHeSplit.xlsx in Excel, then run the command again."
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
