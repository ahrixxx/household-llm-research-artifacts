"""Calendar-based, offline KRW household ledger. No behavior or eligibility inference.

Amounts are integer won. Events are ordered by timestamp, then caller order.
Expiry runs before a valid event at that timestamp. Invalid events are atomic.
Expenses use eligible coupons first, then cash, recording any unmet request.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

KST = timezone(timedelta(hours=9))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def won(value, name="amount"):
    require(type(value) is int and value >= 0, f"{name}: nonnegative integer KRW required")
    return value


def timestamp(value):
    require(isinstance(value, str), "timestamp must be an ISO string")
    try:
        result = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("invalid ISO timestamp") from exc
    require(result.tzinfo is not None and result.utcoffset() is not None,
            "timestamp requires an explicit timezone")
    return result.astimezone(KST)


def identifier(value, name):
    require(isinstance(value, str) and bool(value.strip()), f"{name}: nonempty string required")
    return value


def read_json(path):
    def invalid_constant(value):
        raise ValueError(f"nonfinite JSON constant: {value}")
    return json.loads(Path(path).read_text(), parse_constant=invalid_constant)


class HouseholdLedger:
    """Reusable settlement module. Reserve is household cash, not company equity."""

    def __init__(self, household_id, cash=0, reserve=0):
        self.household_id = identifier(household_id, "household_id")
        self._initial_cash = won(cash, "cash")
        self._initial_reserve = won(reserve, "reserve")
        self._state = dict(cash=cash, reserve=reserve, lots=[], bills={}, seen=set(), entitlements=set(),
                           at=None, totals={key: 0 for key in (
                               "cash_in", "coupon_in", "cash_spent", "coupon_spent", "expired",
                               "consumption", "nonconsumption", "requested", "unmet",
                               "to_reserve", "from_reserve", "bill_due", "bill_paid")})
        self._records = []

    @staticmethod
    def _summary(state):
        return dict(cash=state["cash"], reserve=state["reserve"],
                    coupon=sum(lot["remaining"] for lot in state["lots"]),
                    bill_unpaid=sum(b["remaining"] for b in state["bills"].values()), **state["totals"])

    def summary(self):
        return self._summary(self._state)

    def available_coupons(self):
        """Snapshot at the last applied event; callers must advance the clock first."""
        return [dict(remaining_krw=lot["remaining"], expires_at=lot["expires_at"].isoformat())
                for lot in sorted(self._state["lots"], key=lambda lot: (lot["expires_at"], lot["id"]))
                if lot["remaining"] > 0]

    def unpaid_bills(self):
        """Outstanding cash claims, not additional loan principal or net worth."""
        return [dict(bill_key=key, due_at=b["due_at"].isoformat(), item=b["item"],
                     classification=b["classification"], remaining_krw=b["remaining"])
                for key, b in sorted(self._state["bills"].items(), key=lambda p: p[1]["due_at"])
                if b["remaining"] > 0]

    @property
    def records(self):
        return deepcopy(self._records)

    def _check(self, state):
        t = state["totals"]
        require(state["cash"] == self._initial_cash + t["cash_in"] - t["cash_spent"]
                - t["to_reserve"] + t["from_reserve"], "cash conservation failed")
        require(state["reserve"] == self._initial_reserve + t["to_reserve"] - t["from_reserve"],
                "reserve conservation failed")
        require(sum(lot["remaining"] for lot in state["lots"]) ==
                t["coupon_in"] - t["coupon_spent"] - t["expired"], "coupon conservation failed")
        require(t["cash_spent"] + t["coupon_spent"] == t["consumption"] + t["nonconsumption"],
                "expense classification mismatch")
        unpaid = sum(b["remaining"] for b in state["bills"].values())
        require(t["bill_due"] == t["bill_paid"] + unpaid, "bill conservation failed")
        require(t["requested"] + t["bill_due"] == t["consumption"] + t["nonconsumption"] + t["unmet"] + unpaid,
                "requested versus realized expense mismatch")
        require(all(type(v) is int and v >= 0 for v in self._summary(state).values()),
                "negative or noninteger balance/flow")

    def apply(self, event):
        require(isinstance(event, dict), "event must be an object")
        event = deepcopy(event)
        common = {"id", "at", "kind"}
        fields = {
            "checkpoint": set(), "cash_income": {"amount"},
            "coupon_grant": {"amount", "expires_at", "entitlement_key"},
            "expense": {"amount", "coupon_eligible_amount", "classification", "item"},
            "transfer": {"amount", "direction"},
            "bill_due": {"amount", "bill_key", "classification", "item"},
            "bill_payment": {"amount", "bill_key"},
        }
        kind = event.get("kind")
        require(isinstance(kind, str) and kind in fields, "unknown event kind")
        require(set(event) == common | fields[kind], "missing or unexpected event fields")
        event_id = identifier(event["id"], "event id")
        require(event_id not in self._state["seen"], "duplicate event id")
        at = timestamp(event["at"])
        require(self._state["at"] is None or at >= self._state["at"], "out-of-order event")
        if "amount" in event:
            won(event["amount"])
        if kind == "coupon_grant":
            require(event["amount"] > 0, "coupon grant must be positive")
            expiry = timestamp(event["expires_at"])
            require(expiry > at, "grant must precede expiry")
            entitlement = identifier(event["entitlement_key"], "entitlement_key")
            require(entitlement not in self._state["entitlements"], "duplicate entitlement")
        if kind == "expense":
            won(event["coupon_eligible_amount"], "coupon_eligible_amount")
            require(event["coupon_eligible_amount"] <= event["amount"], "eligibility exceeds request")
            require(event["classification"] in ("consumption", "nonconsumption"),
                    "unknown expense classification")
            identifier(event["item"], "item")
            require(event["classification"] == "consumption" or event["coupon_eligible_amount"] == 0,
                    "nonconsumption cannot use coupons")
        if kind == "transfer":
            require(event["direction"] in ("cash_to_reserve", "reserve_to_cash"), "unknown transfer")
        if kind in ("bill_due", "bill_payment"):
            bill_key = identifier(event["bill_key"], "bill key")
            require(event["amount"] > 0, "bill amount must be positive")
            if kind == "bill_due":
                require(bill_key not in self._state["bills"], "duplicate bill key")
                require(event["classification"] in ("consumption", "nonconsumption"), "unknown bill classification")
                identifier(event["item"], "bill item")
            else:
                require(bill_key in self._state["bills"], "unknown bill key")
                require(event["amount"] <= self._state["bills"][bill_key]["remaining"], "bill overpayment request")

        # Commit only after every validation and conservation check succeeds.
        work = deepcopy(self._state)
        before = self._summary(work)
        expired_lots = []
        for lot in work["lots"]:
            if lot["expires_at"] <= at and lot["remaining"]:
                expired_lots.append(dict(grant_id=lot["id"], amount=lot["remaining"],
                                         expires_at=lot["expires_at"].isoformat()))
                work["totals"]["expired"] += lot["remaining"]
                lot["remaining"] = 0
        t = work["totals"]
        allocation = []
        cash_paid = coupon_paid = unmet = 0
        if kind == "cash_income":
            work["cash"] += event["amount"]
            t["cash_in"] += event["amount"]
        elif kind == "coupon_grant":
            work["lots"].append(dict(id=event_id, expires_at=expiry, remaining=event["amount"]))
            work["entitlements"].add(entitlement)
            t["coupon_in"] += event["amount"]
        elif kind == "expense":
            eligible_left = event["coupon_eligible_amount"]
            for lot in sorted(work["lots"], key=lambda x: (x["expires_at"], x["id"])):
                paid = min(eligible_left, lot["remaining"])
                if paid:
                    lot["remaining"] -= paid
                    eligible_left -= paid
                    coupon_paid += paid
                    allocation.append(dict(grant_id=lot["id"], amount=paid))
            cash_paid = min(event["amount"] - coupon_paid, work["cash"])
            work["cash"] -= cash_paid
            unmet = event["amount"] - coupon_paid - cash_paid
            t["cash_spent"] += cash_paid
            t["coupon_spent"] += coupon_paid
            t[event["classification"]] += cash_paid + coupon_paid
            t["requested"] += event["amount"]
            t["unmet"] += unmet
        elif kind == "transfer":
            to_reserve = event["direction"] == "cash_to_reserve"
            src, dst = ("cash", "reserve") if to_reserve else ("reserve", "cash")
            require(work[src] >= event["amount"], "insufficient transfer funds")
            work[src] -= event["amount"]
            work[dst] += event["amount"]
            t["to_reserve" if to_reserve else "from_reserve"] += event["amount"]
        elif kind in ("bill_due", "bill_payment"):
            if kind == "bill_due":
                work["bills"][bill_key] = dict(due_at=at, item=event["item"],
                                             classification=event["classification"], remaining=event["amount"])
                t["bill_due"] += event["amount"]
            bill = work["bills"][bill_key]
            cash_paid = min(event["amount"], work["cash"])
            work["cash"] -= cash_paid
            bill["remaining"] -= cash_paid
            t["cash_spent"] += cash_paid
            t["bill_paid"] += cash_paid
            t[bill["classification"]] += cash_paid
        work["at"] = at
        work["seen"].add(event_id)
        self._check(work)
        record = dict(event=event, at=at.isoformat(), before=before, after=self._summary(work),
                      cash_paid=cash_paid, coupon_paid=coupon_paid, unmet=unmet,
                      coupon_allocations=allocation, expired_lots=expired_lots)
        if kind in ("bill_due", "bill_payment"):
            record["bill_remaining"] = work["bills"][bill_key]["remaining"]
        self._state = work
        self._records.append(record)
        return deepcopy(record)


def load_policy(path):
    policy = read_json(path)
    require(isinstance(policy, dict), "policy must be an object")
    require(policy.get("currency") == "KRW" and policy.get("timezone") == "Asia/Seoul",
            "unsupported policy currency/timezone")
    require(policy.get("unused_coupon_converts_to_cash") is False, "cash conversion unsupported")
    timestamp(policy["expiry_exclusive"])
    for mapping in (policy["first_round"]["base_amount_per_eligible_person"],
                    policy["first_round"]["mutually_exclusive_region_addition"]):
        require(isinstance(mapping, dict) and bool(mapping), "policy amount mapping required")
        for value in mapping.values():
            won(value, "policy amount")
    won(policy["second_round"]["amount_per_eligible_person"], "policy amount")
    return policy


def policy_grant(policy, request):
    """Translate explicitly supplied eligibility, never infer it from KLIPS income.

    One request per beneficiary/round. An explicitly ineligible request becomes a
    dated checkpoint. Household aggregation happens by applying member grants.
    """
    required = {"id", "at", "kind", "round", "beneficiary_id", "eligible", "basis", "source"}
    require(isinstance(request, dict), "policy request must be an object")
    require(request.get("kind") == "policy_grant", "policy_grant kind required")
    round_number = request.get("round")
    require(type(round_number) is int and round_number in (1, 2), "unknown round")
    if round_number == 1:
        required |= {"tier", "region"}
    require(set(request) == required, "missing or unexpected policy request fields")
    if round_number == 1:
        identifier(request["tier"], "tier")
        identifier(request["region"], "region")
    for field in ("id", "beneficiary_id", "source"):
        identifier(request[field], field)
    require(type(request["eligible"]) is bool, "eligibility must be explicit; unknown is not zero")
    require(request["basis"] in ("observed", "derived", "assumed", "test_assumption"),
            "eligibility provenance required")
    at = timestamp(request["at"])
    rules = policy["first_round" if round_number == 1 else "second_round"]
    require(rules["application_start_date"] <= at.date().isoformat() <= rules["application_end_date"],
            "receipt date outside supported standard window; exception needs separate evidence")
    if round_number == 1:
        require(request["tier"] in rules["base_amount_per_eligible_person"], "unknown tier")
        require(request["region"] in rules["mutually_exclusive_region_addition"], "unknown region")
        amount = (rules["base_amount_per_eligible_person"][request["tier"]]
                  + rules["mutually_exclusive_region_addition"][request["region"]])
    else:
        amount = rules["amount_per_eligible_person"]
    event = dict(id=request["id"], at=request["at"], kind="checkpoint")
    if request["eligible"]:
        event.update(kind="coupon_grant", amount=won(amount), expires_at=policy["expiry_exclusive"],
                     entitlement_key=f"coupon2025:round{round_number}:{request['beneficiary_id']}")
    return event
