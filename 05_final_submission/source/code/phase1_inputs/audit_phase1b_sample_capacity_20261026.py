"""Input-only B final-sample capacity audit; preserves old splits and models."""
import sys,json,hashlib
from pathlib import Path
from collections import defaultdict,Counter
import pandas as pd
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'code'))
from kr_consumption_validation_data import Groups,digest
SOURCE=ROOT/'outputs/phase1_inputs/household_decision_v6_target_state_20261020'
read=lambda p:[json.loads(l) for l in p.read_text().splitlines()]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
links={r['case_id']:r for r in read(SOURCE/'1b/private_linkage.jsonl')}
query={r['case_id']:r for r in read(ROOT/'outputs/phase1_evaluation_v1/v6_b120_20261020/inputs.jsonl')}
xs={r['case_id']:r['model_input'] for r in read(SOURCE/'1b/korean_inputs.jsonl')}
groups = Groups()
first = {}
raw_sources = {}
nodes27 = set()
for w in range(1, 28):
    s = f'{w:02}'
    hp = ROOT/f'data/raw/klips_1_27차_stata/klips{s}h.dta'
    pp = ROOT/f'data/raw/klips_1_27차_stata/klips{s}p.dta'
    with pd.read_stata(hp, iterator=True) as rd:
        cols = [c for c in rd.variable_labels() if c.startswith('hhid') and c[4:].isdigit()]
    for r in pd.read_stata(hp, columns=cols, convert_categoricals=False).to_dict('records'):
        hid = r.get(f'hhid{s}')
        if pd.isna(hid) or hid <= 0:
            continue
        node = f'{s}:{int(hid)}'
        groups.root(node)
        if w == 27:
            nodes27.add(node)
        for c in cols:
            if pd.notna(r[c]) and r[c] > 0:
                groups.join(node, f'{c[4:]}:{int(r[c])}')
    for r in pd.read_stata(pp, columns=['pid',f'hhid{s}'], convert_categoricals=False).to_dict('records'):
        pid, hid = r['pid'], r[f'hhid{s}']
        if pd.notna(pid) and pid > 0 and pd.notna(hid) and hid > 0:
            node = f'{s}:{int(hid)}'
            groups.join(node, first.setdefault(int(pid),node))
    raw_sources[str(hp.relative_to(ROOT))] = sha(hp)
    raw_sources[str(pp.relative_to(ROOT))] = sha(pp)
    if w % 5 == 0:
        print('Family linkage wave',w,flush=True)
for r in links.values():
    assert groups.root(first[r['pid']]) == r['family']
qfamilies = {links[c]['family'] for c in query}
assert len(qfamilies) == 40
rid_family = {digest(n):groups.root(n) for n in nodes27}
allocation = ROOT/'data/allocated/v17_snapshot_2026_10_08'
membership = read(allocation/'current_record_membership.jsonl')
protected = defaultdict(set)
for r in membership:
    if r['role'] in ['phase1_a','phase2','excluded_jobloss_income']:
        assert r['record_id'] in rid_family
        protected[r['role']].add(rid_family[r['record_id']])
# Earlier explicit income exclusions, including those absent in v17.
earlier = ROOT/'outputs/disjoint_phase2_split_v6/private/membership.jsonl'
for r in read(earlier):
    if r['split'] == 'excluded_income_input':
        protected['permanent_income_exclusion'].add(rid_family[r['record_id']])

current_a={r['family'] for r in read(ROOT/'outputs/phase1_evaluation_v1/final_a1000_candidate_20261024/family_audit_private.jsonl')}
protected['current_A_final']=current_a
blocked=set().union(*protected.values());allf={r['family'] for r in links.values()};eligible=allf-blocked
rank=sorted(eligible,key=lambda f:hashlib.sha256(('B-final-proposal-20261026:'+f).encode()).hexdigest())
report={'status':'INPUT_ONLY_PROPOSAL_NOT_FROZEN','total_families':len(allf),'total_events':len(links),'blocked_union':len(allf&blocked),'overlap_by_reason':{k:len(v&allf) for k,v in protected.items()},'eligible_families':len(eligible),'eligible_events':sum(r['family'] in eligible for r in links.values()),'eligible_previous_pilot_families':len(eligible&qfamilies),'old_training_reusable_after_refit':True,'options':{},'target_values_read':False,'new_calls':0,'new_fits':0}
private=[]
for n in [300,400,500]:
 if n>=len(rank):continue
 test=set(rank[:n]);train=eligible-test
 tr=[c for c,r in links.items() if r['family'] in train];te=[c for c,r in links.items() if r['family'] in test]
 assert not train&test
 report['options'][str(n)]={'evaluation_families':n,'evaluation_events':len(te),'training_families':len(train),'training_events':len(tr),'evaluation_target_year_records':sum(len(xs[c]['target_years']) for c in te),'evaluation_prior_pilot_families':len(test&qfamilies)}
 for c,r in links.items():private.append({'option':n,'case_id':c,'family':r['family'],'role':'evaluation' if r['family'] in test else 'training' if r['family'] in train else 'protected','previous_pilot_family':r['family'] in qfamilies})
report['five_fold_alternative']={'evaluation_families':len(eligible),'approx_training_families_per_fold':[len(rank)-((len(rank)+4)//5),len(rank)-len(rank)//5],'note':'Family-grouped out-of-fold comparison, not one untouched final holdout; separate design choice'}
out=ROOT/'outputs/phase1_evaluation_v1/phase1b_sample_proposal_20261026';out.mkdir(exist_ok=False)
(out/'candidate_roles_private.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in private))
report['private_roles_sha256']=sha(out/'candidate_roles_private.jsonl')
for p in [out/'summary.json',ROOT/'docs/evidence/phase1b_sample_capacity_2026_10_26.json']:p.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2))
