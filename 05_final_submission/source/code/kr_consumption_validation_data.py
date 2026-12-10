"""Build a LOCAL development packet for conditional annual living-expense prediction.

No API calls, model fitting, AI shocks, monthly paths, or final holdout claims.
Read strict feature allowlists; outcomes, weights and identifiers stay separate.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

import pandas as pd

from coupon_inputs import amount, conditional_amount, integer

ROOT = Path(__file__).resolve().parents[1]
VERSION = "annual_living_expense_development_v1"
INCOME_GROUPS = {
    "labor": (2101, [2102]),
    "financial": (2111, list(range(2112, 2117))),
    "real_estate": (2121, list(range(2122, 2127))),
    "social_insurance": (2131, [2134, 2136, 2138, 2140, 2142]),
    "transfers": (2151, [2152, 2153, 2155, 2157, 2158, 2159, 2160, 4002, 4004]),
    "other": (2181, list(range(2183, 2192))),
}
STOCKS = {"bank_deposit": (2561, 2562), "stocks_bonds_trusts": (2563, 2564)}


def var(wave, suffix):
    return f"h{wave}{suffix:04d}"


def income_specs(wave):
    return {name: (var(wave, flag), [var(wave, x) for x in fields]
                  + ([var(wave, 2162)] if name == "transfers" and wave == 26 else []))
            for name, (flag, fields) in INCOME_GROUPS.items()}


def feature_columns():
    result = {25: [var(25, 150)], 26: [var(26, 2301), var(26, 2401), var(26, 2402)], 27: []}
    for pair in STOCKS.values():
        result[25].extend(var(25, x) for x in pair)
    for wave in (26, 27):
        for flag, fields in income_specs(wave).values():
            result[wave].extend([flag, *fields])
        result[wave].extend([var(wave, 2132), var(wave, 4001), var(wave, 4003)])
    return {w: sorted(set(cols)) for w, cols in result.items()}


FEATURE_COLUMNS = feature_columns()


def annual_income(row, wave):
    """Guide pp.198-203 sum; negative sentinels invalidate, skips remain explicit.

    Group=absent yields zero only with no positive conflicting component.
    Present financial/real-estate/labor groups require complete numeric values.
    Present transfers/other: system-missing subitems follow guide's row-sum
    treatment, but preserve their names and refuse an all-empty positive group.
    Social-insurance recipient count identifies applicable amount slots.
    """
    groups = {}
    for name, (flag, fields) in income_specs(wave).items():
        presence = integer(row.get(flag))
        relevant = list(fields)
        skips = []
        reasons = []
        vals = [row.get(c) for c in fields]
        if presence == 2:
            if any(pd.notna(x) and float(x) > 0 for x in vals):
                reasons.append("absence_positive_amount_conflict")
            total = None if reasons else 0
        elif presence == 1:
            if name == "social_insurance":
                n = integer(row.get(var(wave, 2132)), 1)
                if n is None or n > 5:
                    reasons.append("invalid_recipient_count")
                else:
                    relevant = fields[:n]
                    if any(pd.notna(row.get(c)) and float(row[c]) > 0 for c in fields[n:]):
                        reasons.append("positive_amount_outside_recipient_count")
            converted = []
            for c in relevant:
                value = row.get(c)
                if pd.isna(value) and name in ("transfers", "other"):
                    skips.append(c)
                    converted.append(0)
                else:
                    converted.append(amount(value)["value_krw"])
            if name == "transfers":
                for f, a in ((4001, 4002), (4003, 4004)):
                    checked = conditional_amount(row.get(var(wave, f)), row.get(var(wave, a)))
                    converted[relevant.index(var(wave, a))] = checked["value_krw"]
            if any(x is None for x in converted):
                reasons.append("missing_or_negative_amount")
            if converted and all(x == 0 for x in converted):
                reasons.append("present_group_without_positive_amount")
            total = None if reasons else sum(converted)
        else:
            reasons.append("unknown_presence_flag")
            total = None
        if name == "transfers" and presence == 2:
            for f, a in ((4001, 4002), (4003, 4004)):
                if integer(row.get(var(wave, f))) == 1:
                    total = None
                    reasons.append("absent_transfers_with_reported_tax_credit")
        groups[name] = dict(value_krw=total, source_variables=[flag, *fields],
                            system_missing_subitems_as_zero=skips, issues=reasons)
    values = [x["value_krw"] for x in groups.values()]
    return dict(reference_year=wave + 1996, unit="nominal_KRW_per_year",
                definition="KLIPS_six_source_income_including_irregular_receipts",
                total_krw=sum(values) if all(v is not None for v in values) else None,
                components=groups)


def make_input(row25, row26, row27):
    """An explicit serializer: never pass an original Stata row to a model."""
    stocks = {name: dict(conditional_amount(row25.get(var(25, f)), row25.get(var(25, a))),
                        source_variables=[var(25, f), var(25, a)])
              for name, (f, a) in STOCKS.items()}
    return dict(
        task="conditional_annual_living_expense_prediction", target_year=2023,
        output_unit="nominal_KRW_per_month_annual_average",
        household_size_at_2022_interview=integer(row25.get(var(25, 150)), 1),
        assets_at_2022_interview=dict(reference="2022_interview_not_2023_opening_cash", **stocks),
        past_2022=dict(
            reported_monthly_average_living_expense_krw=amount(row26.get(var(26, 2301)))["value_krw"],
            reported_monthly_average_savings_payments_krw=conditional_amount(
                row26.get(var(26, 2401)), row26.get(var(26, 2402)))["value_krw"],
            income=annual_income(row26, 26)),
        realized_2023_income=annual_income(row27, 27),
    )


class Groups:
    def __init__(self):
        self.parent = {}

    def root(self, x):
        self.parent.setdefault(x, x)
        if self.parent[x] != x:
            self.parent[x] = self.root(self.parent[x])
        return self.parent[x]

    def join(self, a, b):
        a, b = self.root(a), self.root(b)
        self.parent[max(a, b)] = min(a, b)


def family_groups(frames):
    """Group shared roster PIDs and historical household IDs across all rows.

    Household history fields reach earlier waves; member coverage is waves25-27.
    This is a grouping safeguard, not proof every family relationship is known.
    """
    groups = Groups()
    first_pid = {}
    for wave, frame in sorted(frames.items()):
        for row in frame.to_dict("records"):
            hid = integer(row.get(f"hhid{wave}"), 1)
            if hid is None:
                continue
            node = f"{wave:02d}:{hid}"
            groups.root(node)
            for prior in range(1, wave):
                old = integer(row.get(f"hhid{prior:02d}"), 1)
                if old is not None:
                    groups.join(node, f"{prior:02d}:{old}")
            for slot in range(221, 236):
                pid = integer(row.get(var(wave, slot)), 1)
                if pid is not None:
                    groups.join(node, first_pid.setdefault(pid, node))
    return groups


def digest(value):
    return hashlib.sha256(f"{VERSION}:{value}".encode()).hexdigest()[:20]


def collect_candidates(frames):
    """Return every eligible record before development/family reservations."""
    responding = {}
    for wave, frame in frames.items():
        d = frame.loc[frame[f"hwave{wave}"].eq(1) & frame[f"hhid{wave}"].gt(0)]
        if not d[f"hhid{wave}"].is_unique:
            raise ValueError(f"duplicate responding household IDs in wave {wave}")
        responding[wave] = {int(r[f"hhid{wave}"]): r for r in d.to_dict("records")}
    groups = family_groups(frames)
    exclusions = Counter()
    candidates = []
    missing_income = Counter()
    for hid, row27 in sorted(responding[27].items()):
        id25, id26 = (integer(row27.get(f"hhid{w}"), 1) for w in (25, 26))
        if id25 not in responding[25] or id26 not in responding[26]:
            exclusions["missing_responding_wave25_or_wave26"] += 1
            continue
        row25, row26 = responding[25][id25], responding[26][id26]
        if integer(row26.get("hhid25"), 1) != id25:
            exclusions["inconsistent_household_history"] += 1
            continue
        x = make_input(row25, row26, row27)
        if x["household_size_at_2022_interview"] is None or x["past_2022"]["reported_monthly_average_living_expense_krw"] is None:
            exclusions["missing_required_past_information"] += 1
            continue
        for label, inc in (("2022", x["past_2022"]["income"]), ("2023", x["realized_2023_income"])):
            for name, value in inc["components"].items():
                if value["value_krw"] is None:
                    missing_income[f"{label}:{name}"] += 1
        # Require complete income for this small packet, not for a final cohort.
        if any(inc["total_krw"] is None for inc in (x["past_2022"]["income"], x["realized_2023_income"])):
            exclusions["incomplete_income"] += 1
            continue
        # No target-magnitude or target-error selection. Zero remains valid.
        y = amount(row27.get(var(27, 2301)))["value_krw"]
        if y is None:
            exclusions["missing_target"] += 1
            continue
        candidates.append(dict(record_id=digest(f"27:{hid}"),
                               group_id=digest(groups.root(f"27:{hid}")),
                               inputs=x, target=y, hhid27=hid,
                               weight=float(row27["nw27h"]) if pd.notna(row27.get("nw27h")) else None))
    assert len(candidates) + sum(exclusions.values()) == len(responding[27])
    return candidates, dict(responding_households={str(w): len(d) for w, d in responding.items()},
                           eligible_candidates=len(candidates), exclusions=dict(exclusions),
                           unknown_income_components=dict(missing_income))


def build_packet(frames, limit=20):
    if limit < 1:
        raise ValueError("positive development sample size required")
    candidates, counts = collect_candidates(frames)
    selected = []
    chosen_groups = set()
    for item in sorted(candidates, key=lambda r: r["record_id"]):
        if item["group_id"] not in chosen_groups and len(selected) < limit:
            selected.append(item)
            chosen_groups.add(item["group_id"])
    remaining = [r for r in candidates if r["group_id"] not in chosen_groups]
    assert not chosen_groups.intersection(r["group_id"] for r in remaining)
    audit = dict(version=VERSION, status="LOCAL_DEVELOPMENT_DATA_ONLY",
                 **counts,
                 development_records=len(selected), development_groups=len(chosen_groups),
                 remaining_candidates=len(remaining),
                 additional_related_records_reserved_for_development=len(candidates)-len(selected)-len(remaining),
                 independent_final_holdout_established=False,
                 outcome_metrics_computed=False, live_llm_calls=0,
                 target="h272301: reported annual-average monthly living expenses in 2023",
                 source_unit="10,000 KRW", output_unit="nominal KRW",
                 selection="fixed hash order; one record per family component; no target magnitude used",
                 feature_columns=FEATURE_COLUMNS)
    return selected, remaining, audit


def read_frames(raw):
    frames, provenance = {}, {}
    for wave in (25, 26, 27):
        path = raw / f"klips{wave}h.dta"
        with pd.io.stata.StataReader(path) as reader:
            labels = reader.variable_labels()
        cols = set(FEATURE_COLUMNS[wave]) | {f"hwave{wave}", f"hhid{wave}"}
        cols |= {f"hhid{w:02d}" for w in range(1, wave)}
        cols |= {var(wave, s) for s in range(221, 236)}
        if wave == 27:
            cols |= {"h272301", "nw27h"}
        if not cols <= labels.keys():
            raise ValueError(f"missing columns in wave {wave}: {sorted(cols-labels.keys())}")
        frames[wave] = pd.read_stata(path, columns=sorted(cols), convert_categoricals=False)
        provenance[path.name] = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                     variable_labels={c: labels[c] for c in sorted(cols)})
    return frames, provenance


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw/klips_1_27차_stata")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/consumption_validation_development_v1")
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_relative_to(ROOT / "outputs") or out.exists():
        raise ValueError("use a NEW directory within ignored project outputs/")
    ignored = subprocess.run(["git", "check-ignore", "-q", str(out / "inputs.jsonl")], cwd=ROOT)
    if ignored.returncode != 0:
        raise ValueError("microdata output must be git-ignored")
    frames, provenance = read_frames(args.raw)
    selected, remaining, audit = build_packet(frames, args.limit)
    if not selected:
        raise ValueError("no eligible development records")
    out.mkdir(parents=True)
    def jsonl(name, rows):
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_text("".join(json.dumps(r, ensure_ascii=False, allow_nan=False)+"\n" for r in rows))
    jsonl("inputs.jsonl", [dict(record_id=r["record_id"], inputs=r["inputs"]) for r in selected])
    jsonl("evaluation_only/targets.jsonl", [dict(record_id=r["record_id"],
          reported_monthly_average_living_expense_krw=r["target"], reference_year=2023,
          source_variable="h272301", household_weight_2024=r["weight"]) for r in selected])
    jsonl("evaluation_only/development_identifiers.jsonl", [
        {k: r[k] for k in ("record_id", "group_id", "hhid27")} for r in selected])
    jsonl("evaluation_only/unassigned_candidates.jsonl", [
        {k: r[k] for k in ("record_id", "group_id", "hhid27")} for r in remaining])
    write_json(out / "audit.json", audit)
    write_json(out / "source_manifest.json", provenance)
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
