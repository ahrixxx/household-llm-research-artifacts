"""Phase-1 approved scoring contract. No network, no fitting, no target-derived inputs."""
import json
import math
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'phase1_rag_llm'))
from phase1_rag_v1 import ITEMS, Deflator, sha_file, read_jsonl
from phase1_llm_v1 import _items

CONDITIONS = ('baseline', 'rag', 'rag_kli')
VERSION = 'phase1_evaluation_v1_2026_10_09'
DEFAULT_CPI = Path(__file__).resolve().parents[2] / 'data/reference/cpi_annual_national_2020base_2005_2023.json'


def cpi(path=DEFAULT_CPI):
    d = Deflator.from_file(path)
    if d.nominal:
        raise ValueError('Evaluation requires CPI; nominal fallback is forbidden')
    return d


def unique(rows):
    out = {r['case_id']: r for r in rows}
    if len(out) != len(rows):
        raise ValueError('Duplicate case IDs')
    return out


def years_anchor(task, x):
    if task == '1a':
        years, anchor = [x['target_year']], x['past_2022']['consumption']
        if years != [2023] or anchor['reference_year'] != 2022:
            raise ValueError('Invalid A reference years')
    elif task == '1b':
        years, anchor = x['target_years'], x['past_observations'][1]['consumption']
        y = x['event_year']
        if years != [y, y+1, y+2] or anchor['reference_year'] != y-1:
            raise ValueError('Invalid B reference years')
    else:
        raise ValueError('Unknown task')
    return years, anchor


def vector(items):
    return np.array(list(_items(items, 'consumption').values()), dtype=float)


def observed(task, row, years, d):
    blocks = [row['observed_output']] if task == '1a' else row['observed_output']['years']
    if len(blocks) != len(years):
        raise ValueError('Wrong number of observed years')
    values = []
    for block, year in zip(blocks, years):
        if block['reference_year'] != year or block['unit'] != 'nominal_KRW_per_month_annual_average':
            raise ValueError('Observed year/unit mismatch')
        v = vector(block['items'])
        if not math.isclose(sum(v), block['total_12_items_krw'], rel_tol=1e-10, abs_tol=1e-6):
            raise ValueError('Observed item sum mismatch')
        values.append(v * d(1, year))
    return np.array(values)


def prediction(task, obj, years, d):
    blocks = [obj] if task == '1a' else obj['years']
    if len(blocks) != len(years):
        raise ValueError('Wrong number of predicted years')
    values = []
    for t, (block, year) in enumerate(zip(blocks, years)):
        if task == '1b' and block['year_offset'] != t:
            raise ValueError('Prediction year offset mismatch')
        v = vector(block['items'])
        if not math.isclose(sum(v), block['total_12_items_krw'], rel_tol=1e-10, abs_tol=1e-6):
            raise ValueError('Prediction item sum mismatch')
        values.append(v*d(1, year))
    return np.array(values)


def nominal_prediction(task, real_values, years, d):
    blocks = []
    for t, (v, year) in enumerate(zip(real_values, years)):
        it = dict(zip(ITEMS, (np.asarray(v)/d(1, year)).tolist()))
        _items(it, 'prediction')
        blocks.append(dict(year_offset=t, items=it, total_12_items_krw=sum(it.values())))
    if task == '1a':
        return {k: v for k, v in blocks[0].items() if k != 'year_offset'}
    return dict(years=blocks)


def persistence(task, x, d):
    years, anchor = years_anchor(task, x)
    v = vector(anchor['items']) * d(1, anchor['reference_year'])
    return nominal_prediction(task, np.repeat(v[None, :], len(years), axis=0), years, d)


def summarize(actual, predicted, anchors, ids):
    """actual N,T,J; predicted N,R,T,J. Average losses before households/years."""
    n, repeats, times, _ = predicted.shape
    error = np.abs(predicted-actual[:, None])
    hh_item = error.mean(axis=1)
    hh_year = hh_item.mean(axis=2)
    total_error = np.abs(predicted.sum(axis=3)-actual[:, None].sum(axis=3)).mean(axis=1)
    rows = []
    for t in range(times):
        items = {}
        for j, name in enumerate(ITEMS):
            positive = actual[:, t, j] > 0
            count = int(positive.sum())
            act_change = actual[:, t, j]-anchors[:, j]
            pred_change = predicted[:, :, t, j]-anchors[:, None, j]
            items[name] = dict(
                mae=float(hh_item[:, t, j].mean()),
                positive_mape=float((error[positive, :, t, j]/actual[positive, None, t, j]*100).mean()) if count else None,
                mape_n=count, mape_coverage=count/n,
                repeat_sd_mean=float(predicted[:, :, t, j].std(axis=1, ddof=1).mean()) if repeats > 1 else None,
                actual_change_mean=float(act_change.mean()), predicted_change_mean=float(pred_change.mean()),
                actual_change_sd=float(act_change.std(ddof=1)) if n > 1 else None,
                predicted_change_sd_mean=float(pred_change.std(axis=0, ddof=1).mean()) if n > 1 else None)
        rows.append(dict(year_offset=t, primary_mae=float(hh_year[:, t].mean()),
                         total_consumption_mae=float(total_error[:, t].mean()), items=items))
    return dict(primary_mae=float(hh_year.mean()), total_consumption_mae=float(total_error.mean()), years=rows), [
        dict(case_id=cid, primary_mae=float(hh_year[i].mean()), year_mae=hh_year[i].tolist()) for i, cid in enumerate(ids)]


def evaluate(task, inputs, targets, predictions, d, baselines=None):
    if d.nominal:
        raise ValueError('CPI is mandatory for scoring')
    xs, ys = unique(inputs), unique(targets)
    if set(xs) != set(ys) or not xs:
        raise ValueError('Inputs and targets must have identical nonempty IDs')
    index = {}
    for row in predictions:
        k = row['key']
        key = (k['case_id'], k['condition'], k['repeat'])
        if k['task'] != task or key[0] not in xs or key[1] not in CONDITIONS or type(key[2]) is not int or key[2] not in range(5):
            raise ValueError('Unexpected prediction key')
        if key in index:
            raise ValueError('Duplicate independent repeat')
        if row['status'] not in ('PARSED', 'FINAL_FAILED', 'PENDING', 'NOT_RUN', 'TRANSPORT_FAILED'):
            raise ValueError('Use v2 collected outcomes; unknown failure is not final failure')
        if row['status'] in ('PARSED','FINAL_FAILED'):
            if type(row.get('attempts')) is not int or row['attempts'] not in range(1,6):
                raise ValueError('Terminal outcomes require 1..5 recorded attempts')
            if row['status']=='FINAL_FAILED' and row['attempts']!=5:
                raise ValueError('Only exhausted schema retries are final failure')
        if row['status'] == 'PARSED':
            prediction(task, row['prediction'], years_anchor(task, xs[key[0]]['model_input'])[0], d)
        index[key] = row
    coverage = {}
    unfinished = 0
    for cond in CONDITIONS:
        rows = [index.get((cid, cond, rep), {'status': 'NOT_RUN'}) for cid in xs for rep in range(5)]
        first = sum(r['status'] == 'PARSED' and r.get('attempts') == 1 for r in rows)
        success = sum(r['status'] == 'PARSED' for r in rows)
        failed = sum(r['status'] == 'FINAL_FAILED' for r in rows)
        waiting = len(rows)-success-failed
        unfinished += waiting
        coverage[cond] = dict(planned_repeats=len(rows), first_success=first, first_success_rate=first/len(rows),
                              valid_repeats=success, recovered_success=sum(r['status']=='PARSED' and r.get('attempts',0)>1 for r in rows),
                              final_failed=failed, final_failure_rate=failed/len(rows), unfinished=waiting,
                              attempt_count=sum(r.get('attempts', 0) for r in rows))
    result = dict(version=VERSION, task=task, unit='real_2023_KRW_per_month_annual_average',
                  original_n=len(xs), coverage=coverage, cpi=d.describe(), scores=None,
                  interpretation='conditional accuracy on common successful households; not population weighted',
                  deferred_metrics=['training_SD_scaled_error'], status='INCOMPLETE' if unfinished else 'COMPLETE')
    if unfinished:
        return result, []  # never score partial runs as if failed/completed
    ids = sorted(cid for cid in xs if all(index[cid,c,r]['status']=='PARSED' for c in CONDITIONS for r in range(5)))
    result.update(common_n=len(ids), omitted_n=len(xs)-len(ids), common_coverage=len(ids)/len(xs))
    if not ids:
        result['status'] = 'NO_COMMON_SUCCESS'
        return result, []
    actual, anchors = [], []
    for cid in ids:
        years, anchor = years_anchor(task, xs[cid]['model_input'])
        actual.append(observed(task, ys[cid], years, d))
        anchors.append(vector(anchor['items'])*d(1,anchor['reference_year']))
    actual, anchors = np.array(actual), np.array(anchors)
    scores, private = {}, []
    for cond in CONDITIONS:
        p = np.array([[prediction(task, index[cid,cond,r]['prediction'], years_anchor(task,xs[cid]['model_input'])[0], d)
                       for r in range(5)] for cid in ids])
        scores[cond], h = summarize(actual, p, anchors, ids)
        private.extend(dict(condition=cond, **row) for row in h)
    for name, rows in (baselines or {}).items():
        if name in CONDITIONS:
            raise ValueError('Baseline label collides with LLM condition')
        b = unique(rows)
        if set(b) != set(xs):
            raise ValueError('Baseline predictions must cover exactly original sample')
        p = np.array([[prediction(task,b[cid]['prediction'],years_anchor(task,xs[cid]['model_input'])[0],d)] for cid in ids])
        scores[name], h = summarize(actual, p, anchors, ids)
        private.extend(dict(condition=name, **row) for row in h)
    result['scores'] = scores
    return result, private
