"""Input-only KDI linkage audit. No simulation, outcome read, or API call."""
from pathlib import Path
import json, hashlib
from collections import Counter
import numpy as np
import pandas as pd
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
SRC = Path.home()/'Desktop/학업·활동/분류대기/활동·학기확인/출처_Downloads'
OUT = ROOT/'outputs/phase2_main50_kdi_linkage_20261210'

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def lines(p): return [json.loads(s) for s in p.read_text().splitlines() if s.strip()]

def main():
    paths = dict(roster=ROOT/'outputs/phase2_main50_frozen_20261130/roster_private.json',
        meta=ROOT/'outputs/phase2_full778_dedup_20261111/roster_private.jsonl',
        scope=ROOT/'outputs/phase2_benchmark590_scope_20261119/scope_private.json',
        kdi=SRC/'고용직업분류 - 경제성반영지표-전달용.xlsx',
        crosswalk=SRC/'한국고용정보원_고용24_직업코드 직업분류코드 매핑정보_20260409.csv',
        labels=ROOT/'data/reference/KSCO7차_직업코드표.csv',
        representative=ROOT/'docs/evidence/kdi_modal_occupation_v1.json')
    hashes={k:digest(p) for k,p in paths.items()}
    selected=json.loads(paths['roster'].read_text())
    meta_rows=lines(paths['meta']); meta={r['record_id']:r for r in meta_rows}
    assert len(meta)==len(meta_rows)
    ids=json.loads(paths['scope'].read_text())['included_record_ids']
    assert len(selected)==len({r['family'] for r in selected})==50
    assert len(ids)==len(set(ids))==590
    assert {r['record_id'] for r in selected}<=set(ids)
    for r in selected:
        m=meta[r['record_id']]
        assert (r['family'],r['target_pid'])==(m['family'],m['target_pid'])
        assert str(m['ksco7'])[0]==r['occupation']
    cw=pd.read_csv(paths['crosswalk'],encoding='cp949',dtype=str)
    a,b='한국표준직업분류코드','한국고용직업분류코드'
    use=cw[a].str.fullmatch(r'\d{4}',na=False)&cw[b].str.fullmatch(r'\d{4}',na=False)
    pairs=cw.loc[use,[a,b]].apply(lambda c:c.str[:3]).drop_duplicates()
    mapping={k:sorted(set(g[b])) for k,g in pairs.groupby(a)}
    labels=pd.read_csv(paths['labels'],dtype=str)
    names=dict(labels.loc[labels['분류수준'].eq('소분류'),['코드','항목명']].itertuples(index=False,name=None))
    wb=load_workbook(paths['kdi'],read_only=True,data_only=True)
    ws=wb['경제성반영 지표']
    assert ws['C2'].value=='AI score 경제성 반영'
    raw=list(ws.iter_rows(min_row=3,max_row=130,max_col=3,values_only=True))
    scores={str(int(code)).zfill(3):dict(B=float(vb),C=float(vc),row=i+3) for i,(code,vb,vc) in enumerate(raw)}
    wb.close()
    assert len(raw)==len(scores)==128
    representatives={r['ksco7']:r for r in json.loads(paths['representative'].read_text())['results']}
    white={c for c in names if c[0] in '123'}
    ref=sorted(set().union(*(mapping.get(c,[]) for c in white))&set(scores))
    thresholds={key:float(np.quantile([scores[c]['C'] for c in ref],q)) for key,q in [('q25',.25),('q50',.5),('q75',.75)]}
    assert len(ref)==66 and abs(thresholds['q75']-.029346342346896898)<1e-12
    def link(m):
        k=str(m['ksco7']); codes=mapping.get(k,[]); found=[c for c in codes if c in scores]
        status='no_crosswalk' if not codes else ('no_score' if not found else ('partial' if len(found)<len(codes) else ('unique' if len(codes)==1 else 'multiple_complete')))
        lo=min((scores[c]['C'] for c in found),default=None); hi=max((scores[c]['C'] for c in found),default=None)
        complete=status in ('unique','multiple_complete')
        high='review' if not complete else ('robust_high' if lo>=thresholds['q75'] else ('robust_lower' if hi<thresholds['q75'] else 'crossing'))
        band=lambda x: int(np.searchsorted([thresholds['q25'],thresholds['q50'],thresholds['q75']],x,side='right'))+1
        rep=codes[0] if status=='unique' else representatives[k]['representative_keco'] if status=='multiple_complete' else None
        if rep:
            assert rep in found
            if status=='multiple_complete':
                assert scores[rep]['C']==representatives[k]['representative_score']
        rep_score=scores[rep]['C'] if rep else None
        rep_band=('high' if rep_score>=thresholds['q75'] else 'below_cutoff') if rep else 'missing_score'
        assert rep_band==m['kdi_band']
        return dict(record_id=m['record_id'],ksco7=k,occupation_name=names.get(k),keco=codes,status=status,
            representative_keco=rep,representative_C=rep_score,representative_band=rep_band,
            representative_quartile=band(rep_score) if rep else None,
            candidate_scores={c:scores[c] for c in found},C_min=lo,C_max=hi,high_band=high,
            quartile_min=band(lo) if complete else None,quartile_max=band(hi) if complete else None)
    rows=[dict(link(meta[r['record_id']]),sample_id=r['sample_id']) for r in selected]
    allrows=[link(meta[r]) for r in ids]
    def stats(rr):
        complete=[r for r in rr if r['status'] in ('unique','multiple_complete')]
        exact=[r['C_min'] for r in complete if r['C_min']==r['C_max']]
        def desc(v): return dict(n=len(v),min=min(v),q25=float(np.quantile(v,.25)),median=float(np.median(v)),mean=float(np.mean(v)),q75=float(np.quantile(v,.75)),max=max(v)) if v else None
        return dict(n=len(rr),status=dict(Counter(r['status'] for r in rr)),high_band=dict(Counter(r['high_band'] for r in rr)),
            representative_score=desc([r['representative_C'] for r in complete]),
            representative_bands=dict(Counter(r['representative_band'] for r in rr)),
            representative_quartiles=dict(Counter(r['representative_quartile'] for r in complete)),
            exact_score=desc(exact),lower_endpoints=desc([r['C_min'] for r in complete]),upper_endpoints=desc([r['C_max'] for r in complete]),
            quartiles=[dict(quartile=i,certain=sum(r['quartile_min']==r['quartile_max']==i for r in complete),possible=sum(r['quartile_min']<=i<=r['quartile_max'] for r in complete)) for i in range(1,5)])
    groups=[]
    for k,n in sorted(Counter(r['ksco7'] for r in rows).items()):
        r=next(r for r in rows if r['ksco7']==k)
        groups.append({key:r[key] for key in ['ksco7','occupation_name','keco','status','C_min','C_max','high_band']}|dict(households=n))
    result=dict(primary_column='C: AI score 경제성 반영',reference='66 unique KECO occupations linked to KSCO7 major 1/2/3; unweighted occupation catalogue, not worker population',
        thresholds=thresholds,selected=stats(rows),candidate590=stats(allrows),occupations=groups,paid_calls=0,
        notes=['Multiple mappings retained as bounds; no averaging or imputation.','Scores are not probabilities of job loss.','Quartiles are descriptive existing-catalogue ranks, not new sample selection.','Scenario choices and outcomes not read or changed.'],
        source_sha256=hashes,source_paths={k:str(p) for k,p in paths.items()})
    assert hashes=={k:digest(p) for k,p in paths.items()}
    assert sum(r['households'] for r in groups)==50
    OUT.mkdir(exist_ok=True)
    for name,obj in [('linkage_private.json',rows),('summary.json',result)]:
        (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
