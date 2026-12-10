"""KLIPS wave-27 observation adapter. No 2025 cash, eligibility or behavior imputation.

CLI writes aggregate diagnostics only. Individual profiles are returned in memory
for a future scenario builder; ordinal IDs are pseudonyms, not anonymization.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path

import pandas as pd

from coupon_accounting import require

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "data/raw/klips_1_27차_stata/klips27h.dta"
INCOME = {name: (f"h272{201 + i * 2}", f"h272{202 + i * 2}")
          for i, name in enumerate(("labor", "financial", "real_estate", "social_insurance",
                                    "transfers", "other"))}
# Conservative accounting categories; not the BOK nine-category crosswalk.
EXPENSES = {
    "h272311": ("food", "consumption"), "h272312": ("dining", "consumption"),
    "h272313": ("public_education", "consumption"), "h272314": ("private_education", "consumption"),
    "h272315": ("vehicle", "unclassified"), "h272316": ("housing", "unclassified"),
    "h272317": ("ceremonial_transfers", "nonconsumption"),
    "h272318": ("health", "consumption"), "h272319": ("recreation", "unclassified"),
    "h272320": ("durables", "consumption"), "h272321": ("telecom", "consumption"),
    "h272323": ("parents_allowance", "internal_transfer"),
    "h272324": ("children_allowance", "internal_transfer"),
    "h272325": ("other_members_allowance", "internal_transfer"),
    "h272326": ("clothing", "consumption"), "h272327": ("donations", "nonconsumption"),
    "h272328": ("national_pension", "nonconsumption"),
    "h272329": ("public_transport", "consumption"),
    "h272330": ("daily_necessities", "consumption"),
    "h272331": ("other", "unclassified"), "h272332": ("health_insurance", "nonconsumption"),
}
PID_COLUMNS = [f"h270{i}" for i in range(221, 236)]
AGE_COLUMNS = [f"h270{i}" for i in range(361, 376)]
OBLIGATION_COLUMNS = ["h271414", "h272660", *(f"h272{i}" for i in range(601, 619))]
COLUMNS = list(dict.fromkeys(["hwave27", "hhid27", "nw27h", "h270150", "h270141", "h270142",
                             "h272301", "h272561", "h272562", *PID_COLUMNS, *AGE_COLUMNS,
                             *(v for pair in INCOME.values() for v in pair), *EXPENSES]))
PENDING = ("opening_spendable_cash_2025", "dated_income_path_2025", "price_and_time_alignment",
           "member_eligibility_and_receipt_dates", "merchant_access_by_item_and_date",
           "mixed_expense_and_allowance_treatment", "debt_and_required_outflow_treatment",
           "income_group_definition")


def number(value):
    if isinstance(value, (bool, str)) or value is None or type(value).__name__ == "bool_":
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def integer(value, minimum=0):
    n = number(value)
    return int(n) if n is not None and n >= minimum and n == n.to_integral_value() else None


def amount(value):
    """만원 -> integer KRW; retain unknowns and disclose any sub-won rounding."""
    n = number(value)
    if n is None or n < 0:
        return dict(value_krw=None, basis="unknown", reason="missing_or_invalid_amount", rounded=False)
    exact = n * 10000
    rounded = exact.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return dict(value_krw=int(rounded), basis="observed", reason=None, rounded=exact != rounded)


def conditional_amount(flag, value):
    flag = integer(flag)
    if flag == 1:
        return amount(value)
    if flag == 2:
        n = number(value)
        if n is not None and n > 0:
            return dict(value_krw=None, basis="unknown", reason="absence_positive_amount_conflict", rounded=False)
        return dict(value_krw=0, basis="derived_from_explicit_absence", reason=None, rounded=False)
    return dict(value_krw=None, basis="unknown", reason="unknown_presence_flag", rounded=False)


def complete_sum(observations):
    values = [v["value_krw"] for v in observations]
    return sum(values) if all(v is not None for v in values) else None


def obligation_observations(row):
    result = dict(rent=dict(amount(row.get("h271414")), source_variables=["h271414"]),
                  vehicle_repayment=dict(amount(row.get("h272660")), source_variables=["h272660"]))
    for i in range(6):
        flag, payment = f"h272{601+3*i}", f"h272{603+3*i}"
        result[f"debt_repayment_{i+1}"] = dict(conditional_amount(row.get(flag), row.get(payment)),
                                             source_variables=[flag, payment])
    return result


def adapt_row(row, profile_id):
    require(isinstance(profile_id, str) and bool(profile_id.strip()), "profile ID required")
    income = {name: dict(conditional_amount(row[f], row[a]), source_variables=[f, a])
              for name, (f, a) in INCOME.items()}
    expenses = {name: dict(amount(row[var]), source_variable=var, classification=category)
                for var, (name, category) in EXPENSES.items()}
    total = dict(amount(row["h272301"]), source_variable="h272301")
    detail_sum = complete_sum(expenses.values())
    gap = (total["value_krw"] - detail_sum
           if total["value_krw"] is not None and detail_sum is not None else None)
    ages = [integer(row[c]) for c in AGE_COLUMNS]
    members = [dict(member_id=f"{profile_id}:slot{i+1}", age_at_2024_interview=age)
               for i, age in enumerate(ages) if age is not None]
    size = integer(row["h270150"], 1)
    weight = number(row["nw27h"])
    require(weight is not None and weight > 0, "positive household weight required")
    return dict(
        profile_id=profile_id, status="OBSERVATIONS_ONLY_NOT_SIMULATION_READY",
        household_weight=float(weight), household_size=size, members=members,
        roster_count_matches_size=size is not None and len(members) == size,
        monthly_income_reference=income, living_expense_reference=total,
        expense_reference_by_item=expenses,
        expense_category_totals={category: complete_sum(v for v in expenses.values()
                                                       if v["classification"] == category)
                                 for category in ("consumption", "nonconsumption", "internal_transfer", "unclassified")},
        reported_minus_item_sum_krw=gap,
        bank_deposit_proxy=dict(conditional_amount(row["h272561"], row["h272562"]),
                                source_variables=["h272561", "h272562"]),
        obligation_reference=obligation_observations(row),
        region_reference=dict(province_code=integer(row["h270141"], 1),
                              city_code=integer(row["h270142"], 1)),
        simulation_inputs={key: dict(value=None, basis="unknown") for key in PENDING},
    )


def build_profiles(frame):
    require(set(COLUMNS) <= set(frame.columns), "required KLIPS columns missing")
    valid_ids = frame.hhid27.map(lambda x: integer(x, 1) is not None)
    responding = frame.hwave27.eq(1) & valid_ids
    valid_weights = frame.nw27h.map(lambda x: number(x) is not None and number(x) > 0)
    base = frame.loc[responding & valid_weights].sort_values("hhid27")
    require(base.hhid27.is_unique, "duplicate responding household IDs")
    profiles, member_pids = [], []
    missing_member_ids = ignored_pid_slots = 0
    for i, row in enumerate(base.to_dict("records")):
        profiles.append(adapt_row(row, f"H{i+1:06d}"))
        for pid_col, age_col in zip(PID_COLUMNS, AGE_COLUMNS):
            pid, age = integer(row[pid_col], 1), integer(row[age_col])
            if age is not None:
                if pid is None:
                    missing_member_ids += 1
                else:
                    member_pids.append(pid)
            elif pid is not None:
                ignored_pid_slots += 1
    counts = Counter(member_pids)
    duplicate_members = sum(n - 1 for n in counts.values() if n > 1)
    roster_ok = (not duplicate_members and not missing_member_ids
                 and all(p["roster_count_matches_size"] for p in profiles))
    audit = dict(
        status="OBSERVATION_ADAPTER_CHECKED" if profiles and roster_ok else "OBSERVATION_ADAPTER_NEEDS_REVIEW",
        raw_rows=len(frame), responding_households=int(responding.sum()),
        positive_weight_households=len(profiles), nonpositive_or_missing_weight=int((responding & ~valid_weights).sum()),
        complete_monthly_income=sum(complete_sum(p["monthly_income_reference"].values()) is not None for p in profiles),
        complete_bank_deposit=sum(p["bank_deposit_proxy"]["value_krw"] is not None for p in profiles),
        positive_reported_living_expense=sum((p["living_expense_reference"]["value_krw"] or 0) > 0 for p in profiles),
        expense_total_mismatches=sum(p["reported_minus_item_sum_krw"] not in (None, 0) for p in profiles),
        incomplete_expense_items=sum(any(v["value_krw"] is None for v in p["expense_reference_by_item"].values()) for p in profiles),
        roster_size_mismatches=sum(not p["roster_count_matches_size"] for p in profiles),
        member_slots=sum(len(p["members"]) for p in profiles),
        duplicate_member_assignments=duplicate_members, missing_member_ids=missing_member_ids,
        positive_pid_slots_without_valid_age=ignored_pid_slots,
        households_with_unclassified_expense=sum((p["expense_category_totals"]["unclassified"] or 0) > 0 for p in profiles),
        households_with_internal_allowances=sum((p["expense_category_totals"]["internal_transfer"] or 0) > 0 for p in profiles),
        policy_simulation_ready_households=0, unresolved_inputs=list(PENDING),
        periods=dict(expenses="2023 monthly average", income="month before 2024 interview",
                     deposits_and_roster="2024 interview"),
        monetary_conversion="만원 × 10000; nearest KRW ROUND_HALF_UP; no inflation or year shift",
        roster_rule="Valid nonnegative integer age slots, cross-checked against reported household size and unique PID. Not 2025 policy household membership.",
        llm_calls=0, empirical_validation=False,
    )
    return profiles, audit


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=False)
    with pd.io.stata.StataReader(args.source) as reader:
        labels = reader.variable_labels()
    loaded_columns = list(dict.fromkeys(COLUMNS + OBLIGATION_COLUMNS))
    frame = pd.read_stata(args.source, columns=loaded_columns, convert_categoricals=False)
    _, audit = build_profiles(frame)
    audit.update(source_sha256=hashlib.sha256(args.source.read_bytes()).hexdigest(),
                 adapter_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                 variable_labels={v: labels[v] for v in loaded_columns},
                 individual_profiles_exported=False)
    (args.output / "report.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    lines = ["# KLIPS 소비쿠폰 입력 연결 점검", "", f"상태: **{audit['status']}**", "",
             "과거 관측값의 입력 변환이다. 2025년 수급·소비·정책 효과를 추정한 결과가 아니다.", "",
             "| 확인 항목 | 수 |", "|---|---:|"]
    lines.extend(f"| {k} | {v} |" for k, v in audit.items() if type(v) is int)
    lines += ["", "## 다음 입력 필요", "", *(f"- {key}" for key in PENDING)]
    (args.output / "report.md").write_text("\n".join(lines) + "\n")
    print(f"{audit['status']}: {args.output.resolve() / 'report.md'}")
    return 0 if audit["status"] == "OBSERVATION_ADAPTER_CHECKED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
