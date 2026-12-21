"""Natural-language item assignment (LLM + fallback) and bill settlement math."""

import re
from typing import Any, Dict, List, Tuple

import config
from llm_client import call_llm_json


def _match_members_in_text(text: str, members: List[str]) -> List[str]:
    lower = text.lower()
    if any(word in lower for word in ("everyone", "all", "everybody", "shared by all")):
        return list(members)
    found: List[str] = []
    for m in members:
        if re.search(rf"\b{re.escape(m.lower())}\b", lower):
            found.append(m)
    return found


def _fallback_assign_items(
    items: List[Dict[str, Any]],
    members: List[str],
    nl_text: str,
) -> Dict[int, List[str]]:
    """Simple sentence-based fallback when no LLM API key is configured."""
    assignments: Dict[int, List[str]] = {}
    if not nl_text.strip():
        return assignments

    clauses = re.split(r"[.;\n]+", nl_text)
    for clause in clauses:
        clause_clean = clause.strip()
        if not clause_clean:
            continue
        clause_members = _match_members_in_text(clause_clean, members)
        if not clause_members:
            continue
        clause_lower = clause_clean.lower()
        for idx, item in enumerate(items):
            item_name = item["name"].lower()
            words = [w for w in re.split(r"[^a-z0-9]+", item_name) if len(w) >= 3]
            if item_name in clause_lower or any(w in clause_lower for w in words):
                existing = assignments.get(idx, [])
                for m in clause_members:
                    if m not in existing:
                        existing.append(m)
                assignments[idx] = existing
    return assignments


def assign_items_from_text(
    items: List[Dict[str, Any]],
    members: List[str],
    nl_text: str,
) -> Tuple[List[Dict[str, Any]], str]:
    """Map natural-language instructions to member lists for each item.

    Only fills items that do not already have an explicit manual assignment,
    or updates all items if nl_text is provided. Returns (updated_items, method).
    """
    if not nl_text or not nl_text.strip() or not members:
        return items, "existing_sheet"

    provider = config.detect_llm_provider()
    if provider != "fallback":
        item_list = [
            {"index": idx, "name": it["name"], "line_total": it["line_total"]}
            for idx, it in enumerate(items)
        ]
        prompt = f"""Match each receipt item to the group members who should pay for it.
Use ONLY names from this exact member list: {members}.
If an item is shared by everyone, list all members.
If an item is shared by multiple people, list all of them so it splits equally.
If an item is not mentioned in the instruction, return an empty list [] for it.

Items:
{item_list}

Instruction:
\"\"\"{nl_text}\"\"\"

Return ONLY a JSON object with this schema:
{{
  "assignments": [
    {{"index": 0, "members": ["Alice", "Bob"]}}
  ]
}}
"""
        resp = call_llm_json(prompt)
        if isinstance(resp, dict) and isinstance(resp.get("assignments"), list):
            member_lookup = {m.lower(): m for m in members}
            updated = [dict(it) for it in items]
            for entry in resp["assignments"]:
                idx = entry.get("index")
                raw_members = entry.get("members") or []
                if isinstance(idx, int) and 0 <= idx < len(updated):
                    clean = [
                        member_lookup[str(m).strip().lower()]
                        for m in raw_members
                        if str(m).strip().lower() in member_lookup
                    ]
                    if clean:
                        updated[idx]["assigned_to"] = ", ".join(clean)
            return updated, f"llm:{provider}"

    fallback_map = _fallback_assign_items(items, members, nl_text)
    updated = [dict(it) for it in items]
    for idx, assigned in fallback_map.items():
        if assigned:
            updated[idx]["assigned_to"] = ", ".join(assigned)
    return updated, "fallback_rules"


def _parse_assigned_members(raw: str, valid_members: List[str]) -> List[str]:
    if not raw:
        return []
    text = str(raw).strip()
    if text.lower() in ("all", "everyone", "everybody"):
        return list(valid_members)
    lookup = {m.lower(): m for m in valid_members}
    parts = [p.strip() for p in re.split(r"[,;/]+", text) if p.strip()]
    matched = [lookup[p.lower()] for p in parts if p.lower() in lookup]
    # Remove duplicates preserving order
    return list(dict.fromkeys(matched))


def compute_balances(
    items: List[Dict[str, Any]],
    members: List[str],
    paid_by: Dict[str, float],
    tax: float,
    service_charge: float,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Compute per-person subtotal, proportional tax/service charge, owed, paid, net.

    Returns (balance_rows, warnings).
    """
    warnings: List[str] = []
    subtotals: Dict[str, float] = {m: 0.0 for m in members}
    assigned_subtotal = 0.0

    for it in items:
        line_total = float(it.get("line_total", 0.0))
        owners = _parse_assigned_members(it.get("assigned_to", ""), members)
        if not owners:
            warnings.append(f"Unassigned item: '{it.get('name')}' ({line_total:.2f})")
            continue
        share = line_total / len(owners)
        for m in owners:
            subtotals[m] += share
        assigned_subtotal += line_total

    # Proportional tax and service charge based on each person's subtotal
    taxes: Dict[str, float] = {m: 0.0 for m in members}
    services: Dict[str, float] = {m: 0.0 for m in members}
    if assigned_subtotal > 0:
        for m in members:
            ratio = subtotals[m] / assigned_subtotal
            taxes[m] = round(tax * ratio, 2)
            services[m] = round(service_charge * ratio, 2)
        # Push any 0.01 rounding remainder onto the member with the largest subtotal
        top_member = max(members, key=lambda m: subtotals[m])
        taxes[top_member] = round(taxes[top_member] + (tax - sum(taxes.values())), 2)
        services[top_member] = round(
            services[top_member] + (service_charge - sum(services.values())), 2
        )

    rows: List[Dict[str, Any]] = []
    for m in members:
        sub = round(subtotals[m], 2)
        t = round(taxes[m], 2)
        s = round(services[m], 2)
        owed = round(sub + t + s, 2)
        paid = round(float(paid_by.get(m, 0.0)), 2)
        net = round(paid - owed, 2)  # + means should receive money, - means owes money
        rows.append(
            {
                "member": m,
                "subtotal": sub,
                "tax_share": t,
                "service_share": s,
                "total_owed": owed,
                "paid": paid,
                "net_balance": net,
            }
        )
    return rows, warnings


def compute_min_transfers(
    balance_rows: List[Dict[str, Any]],
    settled_payments: List[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Greedy min-transfers algorithm: match largest debtor with largest creditor.

    If settled_payments contains transfers already marked Paid? = Yes, those are
    kept as completed records and deducted from balances before computing remaining
    transfers.
    """
    net: Dict[str, float] = {r["member"]: float(r["net_balance"]) for r in balance_rows}
    completed: List[Dict[str, Any]] = []

    if settled_payments:
        for p in settled_payments:
            frm = p.get("from", "")
            to = p.get("to", "")
            amt = round(float(p.get("amount", 0.0)), 2)
            if frm in net and to in net and amt > 0:
                net[frm] = round(net[frm] + amt, 2)
                net[to] = round(net[to] - amt, 2)
                completed.append({"from": frm, "to": to, "amount": amt, "paid": "Yes"})

    debtors = [[m, -bal] for m, bal in net.items() if bal < -0.01]
    creditors = [[m, bal] for m, bal in net.items() if bal > 0.01]

    pending: List[Dict[str, Any]] = []
    while debtors and creditors:
        debtors.sort(key=lambda x: x[1], reverse=True)
        creditors.sort(key=lambda x: x[1], reverse=True)

        d_name, d_amt = debtors[0]
        c_name, c_amt = creditors[0]
        transfer = round(min(d_amt, c_amt), 2)

        pending.append({"from": d_name, "to": c_name, "amount": transfer, "paid": "No"})

        debtors[0][1] = round(d_amt - transfer, 2)
        creditors[0][1] = round(c_amt - transfer, 2)
        if debtors[0][1] <= 0.01:
            debtors.pop(0)
        if creditors[0][1] <= 0.01:
            creditors.pop(0)

    return completed + pending
