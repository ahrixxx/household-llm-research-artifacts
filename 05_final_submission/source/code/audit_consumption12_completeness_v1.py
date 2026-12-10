#!/usr/bin/env python3
"""Read-only availability audit of 12 consumption inputs/targets.

Only completeness/zero flags and aggregate counts are exported. No monetary
amounts, predictions, errors, tuning, imputations or split changes are produced.
"""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/klips_1_27차_stata"
ITEMS = dict(zip(
    [2311, 2312, 2313, 2314, 2316, 2318, 2319, 2320, 2321, 2326, 2329, 2330],
    ["식비", "외식비", "공교육비", "사교육비", "주거비", "보건의료비",
     "교양오락비", "내구재 구입비", "통신비", "피복비", "대중교통비", "생필품 구입비"]))
VERSION = "consumption12_completeness_v1"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def jsonl(p):
    return pd.DataFrame(json.loads(line) for line in p.read_text().splitlines())


def summarize(d):
    out = dict(records=len(d))
    for wave in (26, 27):
        linked = d[f"respondent{wave}"].eq(True)
        complete = d[f"complete{wave}"].eq(True)
        zero = d[f"all_zero{wave}"].eq(True)
        out[f"year{wave - 4 + 2000}"] = dict(
            respondent_linked=int(linked.sum()), complete12=int(complete.sum()),
            linked_but_incomplete=int((linked & ~complete).sum()),
            no_respondent_link=int((~linked).sum()), all12_recorded_zero=int(zero.sum()))
    out["both_years_complete12"] = int((d.complete26.eq(True) & d.complete27.eq(True)).sum())
    out["either_year_all12_zero"] = int((d.all_zero26.eq(True) | d.all_zero27.eq(True)).sum())
    return out


def main():
    old_path = ROOT / "outputs/klips_annual_prediction_v1/private/membership.jsonl"
    draft_path = ROOT / "outputs/targeted_split_v2_draft/private/membership.jsonl"
    phase2_path = ROOT / "outputs/targeted_split_v2_draft/private/phase2_cases.jsonl"
    white_path = ROOT / "outputs/phase2_white_collar_fullpool_v1/private/white_collar_candidate_people.csv"
    sources = [old_path, draft_path, phase2_path, white_path,
               RAW / "klips26h.dta", RAW / "klips27h.dta"]
    hashes = {str(p.relative_to(ROOT)): sha(p) for p in sources}
    manifest = json.loads((old_path.parents[1] / "manifest.json").read_text())
    assert sha(old_path) == manifest["file_sha256"]["private/membership.jsonl"]
    flags, raw_summary, labels = {}, {}, {}
    for wave in (26, 27):
        cols = [f"h{wave}{s}" for s in ITEMS]
        keys = [f"hhid{wave}", "hhid25", f"hwave{wave}"] + (["hhid26"] if wave == 27 else [])
        path = RAW / f"klips{wave}h.dta"
        with pd.io.stata.StataReader(path) as reader:
            vl = reader.variable_labels()
        labels[str(wave)] = {c: vl[c] for c in cols}
        raw = pd.read_stata(path, columns=keys + cols, convert_categoricals=False)
        responding = raw[f"hwave{wave}"].eq(1) & raw[f"hhid{wave}"].gt(0)
        d = raw.loc[responding].copy()
        assert d[f"hhid{wave}"].is_unique
        assert d.loc[d.hhid25.gt(0), "hhid25"].is_unique
        vals = d[cols]
        valid = vals.notna() & np.isfinite(vals) & vals.ge(0)
        f = d[keys].copy()
        f[f"respondent{wave}"] = True
        f[f"complete{wave}"] = valid.all(axis=1)
        f[f"all_zero{wave}"] = vals.eq(0).all(axis=1)
        f[f"missing_items{wave}"] = vals.isna().sum(axis=1)
        f[f"negative_items{wave}"] = vals.lt(0).sum(axis=1)
        f[f"nonfinite_nonmissing_items{wave}"] = (~np.isfinite(vals) & vals.notna()).sum(axis=1)
        flags[wave] = f
        raw_summary[str(wave)] = dict(
            all_file_rows=len(raw), respondent_rows=len(d), nonrespondent_rows=int((~responding).sum()),
            nonrespondent_rows_all12_missing=int(raw.loc[~responding, cols].isna().all(axis=1).sum()),
            complete12=int(valid.all(axis=1).sum()), all12_recorded_zero=int(vals.eq(0).all(axis=1).sum()),
            partial_missing_rows=int((vals.isna().any(axis=1) & ~vals.isna().all(axis=1)).sum()),
            per_item={str(s):dict(name=ITEMS[s], missing=int(vals[f"h{wave}{s}"].isna().sum()),
                negative=int(vals[f"h{wave}{s}"].lt(0).sum()),
                nonfinite_nonmissing=int((~np.isfinite(vals[f"h{wave}{s}"]) & vals[f"h{wave}{s}"].notna()).sum()),
                recorded_zero=int(vals[f"h{wave}{s}"].eq(0).sum()),
                value_999999=int(vals[f"h{wave}{s}"].eq(999999).sum())) for s in ITEMS})

    # Link observed 2023 consumption via hhid27 -> observed hhid26, never row order.
    f26 = flags[26].drop(columns=["hhid25", "hwave26"])
    linked = flags[27].merge(f26, on="hhid26", how="left", validate="many_to_one")
    flagcols = [c for c in linked if c.startswith(("respondent", "complete", "all_zero", "missing_items", "negative_items", "nonfinite"))]
    summaries = {"all_wave27_respondents": summarize(linked)}
    private = ROOT / "outputs" / VERSION / "private"
    private.mkdir(parents=True, exist_ok=True)
    frames = {}
    for name, path in [("old_split", old_path), ("draft_v2_old_mapping", draft_path)]:
        members = jsonl(path)
        out = members.merge(linked[["hhid27", "hhid25"] + flagcols], on="hhid27", how="left", validate="one_to_one")
        assert len(out) == 10955 and out.respondent27.all()
        frames[name] = out
        summaries[name] = dict(all=summarize(out), by_split={str(k):summarize(g) for k,g in out.groupby("split")})
        if "sampling_component" in out:
            summaries[name]["by_sampling_component"] = {str(k):summarize(g) for k,g in out.groupby("sampling_component")}
        out.to_json(private / f"{name}_availability.jsonl", orient="records", lines=True, force_ascii=False)
    cases = jsonl(phase2_path)
    phase2 = cases[["record_id", "phase2_group"]].merge(frames["draft_v2_old_mapping"], on="record_id", validate="one_to_one")
    summaries["phase2_old_300_draft"] = dict(all=summarize(phase2), by_group={str(k):summarize(g) for k,g in phase2.groupby("phase2_group")})

    white = pd.read_csv(white_path, usecols=["record_id"], dtype=str).drop_duplicates()
    white_old = white.merge(frames["old_split"], on="record_id", validate="one_to_one")
    summaries["white_collar_in_existing_cohort"] = summarize(white_old)
    # Include the 71 baseline households outside the historical cohort, without
    # pretending that their missing family assignments have been reconstructed.
    outside = white.loc[white.record_id.str.startswith("raw25:")].copy()
    outside["hhid25"] = outside.record_id.str.removeprefix("raw25:").astype(int)
    o26 = outside.merge(flags[26].loc[flags[26].hhid25.gt(0)].drop(columns=["hwave26"]), on="hhid25", how="left", validate="one_to_one")
    o27 = flags[27].loc[flags[27].hhid25.gt(0)].drop(columns=["hhid26", "hwave27"])
    outside_flags = o26.merge(o27, on="hhid25", how="left", validate="one_to_one")
    summaries["white_collar_outside_existing_cohort"] = summarize(outside_flags)
    summaries["white_collar_full_pool"] = summarize(pd.concat([white_old, outside_flags], ignore_index=True))
    assert len(white_old) + len(outside_flags) == len(white) == 3327

    assert all(sha(p) == hashes[str(p.relative_to(ROOT))] for p in sources)
    evidence = dict(version=VERSION, date="2026-10-06", status="AVAILABILITY_AUDIT_ONLY",
        target_year=2023, prior_input_year=2022, unit="만원/월평균; no rescaling performed",
        validity_rule="respondent linked; all 12 numeric, finite and nonnegative; recorded zeros retained",
        missing_rule="Stata missing or negative code invalid; -1 is documented unknown/nonresponse; other negatives flagged",
        source_hashes=hashes, variable_labels=labels, raw_wave_summary=raw_summary, scopes=summaries,
        outputs_contain="aggregate counts and private availability flags only; no consumption amounts",
        boundaries=["Target amounts read only to compute availability and zero flags",
            "No target magnitudes, errors or distributions used to select/tune a model or split",
            "All-zero is a review flag, not an exclusion rule and not proof of genuine zero spending",
            "No household selected/dropped/replaced; old and draft membership hashes unchanged",
            "Old 300-case draft predates the new modal occupational representative",
            "Availability does not establish accuracy, outlier policy, full input readiness or phase2 asset/benefit readiness",
            "No money-value target dataset, API call, fitting or policy simulation created"],
        code_sha256=sha(Path(__file__)))
    (ROOT / f"docs/evidence/{VERSION}.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps(summaries, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
