"""Offline final three-repeat analysis; no API calls, fitting, or data mutation."""
import json, hashlib, collections
from pathlib import Path
import numpy as np
from household_decision_v2 import ITEMS
from score_phase1a_three_repeats_20261025 import score_frozen_cohort, ARMS

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'outputs/phase1_evaluation_v1/final_a1000_candidate_20261024'
LIVE=OUT/'three_repeat_recovery41'
DEST=OUT/'analysis_three_20261026'
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def key(r):return r['case_id'],r['arm'],r['repeat']
def main():
 assert not DEST.exists(),'Preserve completed analysis'
 status=json.loads((LIVE/'status.json').read_text());assert status['completed']==6000 and status['unrequested']==0
 rows=read(LIVE/'results.jsonl');dispatch=read(LIVE/'dispatch.jsonl');jobs=read(LIVE/'schedule_private.jsonl')
 jm={key(j):j for j in jobs}
 assert len(rows)==len(dispatch)==len(jm)==6000
 assert len({key(r) for r in rows})==6000 and {key(r) for r in rows}==set(jm)=={key(r) for r in dispatch}
 for r in dispatch:assert r['request_sha256']==hashlib.sha256(json.dumps(jm[key(r)],sort_keys=True).encode()).hexdigest()
 cp=OUT/'approved_cohort_three_repeats_20261025/cohort_private.json'
 cohort=json.loads(cp.read_text());assert cohort['repeats']==3
 assigned=cohort['assigned'];eligible=cohort['primary_eligible'];assert len(assigned)==1000 and len(eligible)==999
 # Deterministic sample fixed before numeric target loading; semantic review remains pending.
 DEST.mkdir()
 sample=sorted(assigned,key=lambda c:hashlib.sha256(('semantic-final-20261024:'+c).encode()).hexdigest())[:30]
 semantic=[{'case_id':c,'repeat':int(hashlib.sha256(('semantic-repeat:'+c).encode()).hexdigest(),16)%3} for c in sample]
 save(DEST/'semantic_sample_private.json',{'selection':'Deterministic case-ID hash, fixed before numerical target analysis; wording/seed operationalized on 2026-10-26','households':semantic,'arms':list(ARMS),'planned_judgments':720,'review_status':'pending; no semantic correctness claim'})
 inputs={r['case_id']:r['model_input'] for r in read(OUT/'inputs.jsonl')}
 arms={a:{} for a in ARMS}
 for r in rows:
  if r['status']=='PARSED':arms[r['arm']].setdefault(r['case_id'],{})[r['repeat']]=np.array([r['parsed']['prediction']['2023'][k] for k in ITEMS],float)
 base={};paths=[]
 frozen=json.loads((OUT/'five_repeat_preparation/manifest.json').read_text())
 for p in sorted((OUT/'five_repeat_preparation').glob('*_predictions_private.jsonl')):
  assert sha(p)==frozen['files'][p.name]
  name=p.name.removesuffix('_predictions_private.jsonl');base[name]={r['case_id']:np.array(r['prediction_real2023'],float) for r in read(p)};paths.append(p)
 assert len(base)==8 and all(set(v)==set(assigned) for v in base.values())
 anchors=base['persistence']
 tp=ROOT/'outputs/phase1a_consumption12_cases_v2_member_earnings/evaluation/targets.jsonl'
 targets={}
 for r in read(tp):
  o=r['observed_output'];assert o['reference_year']==2023
  targets[r['case_id']]=np.array([o['items'][k] for k in ITEMS],float)
  assert np.isclose(targets[r['case_id']].sum(),o['total_12_items_krw'])
 assert set(targets)==set(assigned)
 assert all(np.isfinite(v).all() and (v>=0).all() for v in targets.values())
 report=score_frozen_cohort(cp,targets,anchors,arms,base)
 ids=[c for c in eligible if all(set(arms[a].get(c,{}))=={0,1,2} for a in ARMS)]
 Y=np.array([targets[c] for c in ids]);A=np.array([anchors[c] for c in ids]);actual=Y-A
 arrays={a:np.array([[arms[a][c][i] for i in range(3)] for c in ids]) for a in ARMS}
 arrays.update({n:np.array([v[c] for c in ids])[:,None,:] for n,v in base.items()})
 report['actual_primary']={'mean_total':float(Y.sum(1).mean()),'mean_total_change':float(actual.sum(1).mean()),'between_household_change_sd':float(actual.sum(1).std(ddof=1))}
 details={};losses={}
 for n,X in arrays.items():
  E=X-Y[:,None,:];losses[n]=abs(E).mean((1,2));change=X.sum(2)-A.sum(1)[:,None]
  assert np.isclose(losses[n].mean(),report['primary_complete_three']['models'][n]['item_mae'])
  z={'item_maes':dict(zip(ITEMS.values(),abs(E).mean((0,1)).tolist())),
     'item_biases':dict(zip(ITEMS.values(),E.mean((0,1)).tolist())),
     'per_repeat_between_household_total_change_sd_mean':float(change.std(0,ddof=1).mean()),
     'item_mape_positive_targets':{label:{'households':int((Y[:,i]>0).sum()),'mape_percent':float((abs(E[Y[:,i]>0,:,i])/Y[Y[:,i]>0,i,None]).mean()*100) if (Y[:,i]>0).any() else None} for i,label in enumerate(ITEMS.values())}}
  if n in ARMS:
   sd=X.std(1,ddof=1);totalsd=X.sum(2).std(1,ddof=1)
   z['repeat_stability']={'mean_item_sd':float(sd.mean()),'item_mean_sd':dict(zip(ITEMS.values(),sd.mean(0).tolist())),'total_sd_mean':float(totalsd.mean()),'total_sd_median':float(np.median(totalsd)),'total_sd_p90':float(np.quantile(totalsd,.9))}
  details[n]=z
 report['primary_details']=details
 report['paired_household_outcomes']={ref:{'improved_by_more_than_1won':int((losses['catboost_llm']-losses[ref]<-1).sum()),'worse_by_more_than_1won':int((losses['catboost_llm']-losses[ref]>1).sum()),'within_1won':int((abs(losses['catboost_llm']-losses[ref])<=1).sum())} for ref in ['catboost_mae','llm_v61']}
 C=arrays['catboost_mae'];N=arrays['catboost_llm'];revision=N-C;benefit=np.broadcast_to(abs(C-Y[:,None,:]),N.shape)-abs(N-Y[:,None,:])
 report['revisions']={str(t):{'changed_fraction':float((abs(revision)>t).mean()),'changed_count':int((abs(revision)>t).sum()),'improved_fraction_among_changed':float((benefit[abs(revision)>t]>1).mean()),'worse_fraction_among_changed':float((benefit[abs(revision)>t]<-1).mean()),'within_1won_fraction_among_changed':float((abs(benefit[abs(revision)>t])<=1).mean())} for t in [1,1000,10000]}
 links={r['case_id']:r for r in read(ROOT/'outputs/phase1_inputs/phase1a_all_target_states_20261020/evaluation/state_linkage_private.jsonl')}
 groups={}
 for g in sorted({links[c]['classifications']['2023']['composition'] for c in assigned}):
  mask=np.array([links[c]['classifications']['2023']['composition']==g for c in ids]);n=int(mask.sum())
  groups[g]={'assigned':sum(links[c]['classifications']['2023']['composition']==g for c in assigned),'primary_complete':n,'models':{name:float(loss[mask].mean()) for name,loss in losses.items()} if n else {}}
 for name in losses:assert np.isclose(sum(v['primary_complete']*v['models'][name] for v in groups.values() if v['primary_complete'])/len(ids),losses[name].mean())
 report['composition_groups_descriptive']=groups
 quality={}
 for a in ARMS:
  rr=[r for r in rows if r['arm']==a];valid=[r for r in rr if r['status']=='PARSED'];ps=[r['parsed'] for r in valid]
  quality[a]={'statuses':dict(collections.Counter(r['status'] for r in rr)),
   'valid_repeats_per_household':dict(collections.Counter(len(arms[a].get(c,{})) for c in assigned)),
   'parsed_with_format_normalizations':sum(bool(p.get('format_normalizations')) for p in ps),
   'parsed_with_judgment_structure_errors':sum(bool(p['judgment_structure_errors']) for p in ps),
   'parsed_with_strict_fact_readback_mismatch':sum(not all(p['facts_match'].values()) for p in ps),
   'parsed_with_reference_errors':sum(bool(p['reference_errors']) for p in ps),
   'direction_amount_checks':{k:{'pass':sum(bool(ch.get(k)) for p in ps for ch in p['direction_amount_checks']),'total':sum(len(p['direction_amount_checks']) for p in ps)} for k in ['anchor_year_correct','anchor_amount_correct','direction_matches_amount','change_matches_amount']}}
 report.update(quality_diagnostics=quality,unit='2023 KRW/month',cost_accounted_including_unknown_reserve_usd=status['accounted_no_cache_plus_unknown_reserve_usd'],
  notes=['Primary: same households, both arms complete three; per-response loss before repeat and equal-household averaging.',
  'Two prespecified paired contrasts; household bootstrap 10000, seed20261024, Bonferroni97.5% intervals.',
  '999 eligible; 1 B-development-exposed case kept in all1000 sensitivity and separate local descriptive results.',
  'Numeric predictions retained despite diagnostic inconsistencies. No missing imputation, retries, refits, or new API calls.',
  'Strict fact/reference matching is not semantic correctness. Blinded T01-T08 review remains pending.',
  'Subgroups, item metrics, MAPE and revisions are secondary/descriptive; no subgroup causal claims.',
  'A1000 remains subject to recorded historical cross-task training exception; not universally untouched across tasks.',
  'No phase2 winner or policy generalization inferred from this 1-A comparison.'])
 save(DEST/'comparison.json',report)
 save(DEST/'household_losses_private.json',[{'case_id':c,'losses':{n:float(v[i]) for n,v in losses.items()}} for i,c in enumerate(ids)])
 sourcepaths=[tp,cp,OUT/'inputs.jsonl',LIVE/'results.jsonl',LIVE/'dispatch.jsonl',LIVE/'schedule_private.jsonl',Path(__file__),Path(__file__).with_name('score_phase1a_three_repeats_20261025.py'),*paths]
 save(DEST/'analysis_manifest.json',{'sources':{str(p.relative_to(ROOT)):sha(p) for p in sourcepaths},'new_api_calls':0,'refits':0,'targets_access_authorized_by':'User: 분석 after collection completion','bootstrap_draws':10000,'seed':20261024,'semantic_sample_sha256':sha(DEST/'semantic_sample_private.json')})
 # Only aggregate reports go to research evidence; single exposed household stays private.
 public=json.loads(json.dumps(report));public.pop('exposure_flagged_available_descriptive')
 save(ROOT/'docs/evidence/phase1a_final_three_analysis_2026_10_26.json',public)
 print(json.dumps({k:report[k] for k in ['primary_complete_three','all_assigned_available_sensitivity','missing_draws','eligible_incomplete','actual_primary','paired_household_outcomes']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
