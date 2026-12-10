"""Offline revision-effect audit. No transport imports/calls; private rows stay outputs.
All98 equal household weights; complete96 cross-check. Thresholds descriptive only.
"""
import json, hashlib, re
from collections import Counter
import numpy as np
import analyze_catboost_llm_a98_20261021 as source
from korean_contract_v2 import resolve, equal
b=source.b
ROOT=b.ROOT
OUT=source.OUT
DEST=OUT/'revision_audit_20261024'
ITEMS=b.ITEMS

def save(p,v):
 p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def stats(v):
 v=np.asarray(v,float)
 return {'mean':float(v.mean()),'sd':float(v.std(ddof=1)) if len(v)>1 else None}
def label(d,t=1):return 'improved' if d < -t else 'worsened' if d > t else 'unchanged'
def main():
 DEST.mkdir(exist_ok=True)
 paths=[OUT/'inputs.jsonl',OUT/'targets.jsonl',OUT/'jobs.jsonl',OUT/'recovery3/results.jsonl',OUT/'recovery3/dispatch.jsonl']
 hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
 inputs=source.read(paths[0]);xs={r['case_id']:r['model_input'] for r in inputs};ids=list(xs)
 ys={r['case_id']:np.array([r['observed_output']['years'][0]['items'][k] for k in ITEMS]) for r in source.read(paths[1])}
 rows=source.read(paths[3]); valid=[r for r in rows if r['status']=='PARSED'];draws=source.draws(rows)
 old=source.draws(source.read(source.a.RUN/'recovery5/results.jsonl'))
 cat={r['case_id']:np.array(r['prediction_real2023']) for r in source.read(source.a.OUT/'catboost_mae/predictions_private.jsonl')}
 jm={(r['case_id'],r['repeat']):r for r in source.read(paths[2])}
 assert len(rows)==len(jm)==294 and len(valid)==292 and len(draws)==98
 assert len({(r['case_id'],r['repeat']) for r in rows})==294
 for r in source.read(paths[4]):
  assert r['request_sha256']==hashlib.sha256(json.dumps(jm[r['case_id'],r['repeat']],sort_keys=True).encode()).hexdigest()
 for c,x in xs.items():
  assert np.allclose(cat[c],list(x['통계모형예측']['항목별예측액'].values()),rtol=0,atol=0)
  for repeat in draws[c]:assert json.loads(jm[c,repeat]['messages'][1]['content'])['가구입력']==x
 linkroot=ROOT/'outputs/phase1_inputs/phase1a_all_target_states_20261020'
 links={r['case_id']:r for role in ['training','development'] for r in source.read(linkroot/role/'state_linkage_private.jsonl') if r['case_id'] in xs}
 assert set(links)==set(ids)
 cells=[];facts=Counter();numeric=Counter();refcount=0;refbad=0
 for r in valid:
  c=r['case_id'];x=xs[c];p=r['parsed'];n=len(draws[c]);facts.update(k for k,v in p['facts_match'].items() if not v)
  for j,(key,item) in enumerate(ITEMS.items()):
   q=p['reported_judgments']['2023'][item];pred=p['prediction']['2023'][key];cb=cat[c][j];y=ys[c][j];base=x['past_2022']['consumption']['items'][item]
   references=[]
   for ref in q['관측근거']:
    refcount+=1
    try:ok=equal(resolve(x,ref['경로']),ref['값'])
    except (ValueError,KeyError,IndexError,TypeError):ok=False
    if not ok:refbad+=1;references.append(ref)
   checks={'anchor_year':q['기준연도']==2022,'anchor_amount':abs(q['기준소비액']-base)<=1e-6,'change_amount':abs(q['변화금액']-(pred-base))<=1e-6,'direction':q.get('변화방향')==('증가' if pred>base else '감소' if pred<base else '유지'),'final_amount':q['최종소비추정액']==pred}
   numeric.update(k for k,v in checks.items() if not v)
   # Narrow extraction: only explicit CatBoost prediction amount in won, no semantic verdict.
   prose=q['크기판단근거'];m=re.search(r'CatBoost[^。.!?\n]{0,45}?(?:예측(?:액)?|추정치?)\s*([\d,]+(?:\.\d+)?)\s*원',prose)
   cited=float(m[1].replace(',','')) if m else None
   cells.append(dict(case_id=c,repeat=r['repeat'],item=item,item_key=key,weight=1/n,catboost=float(cb),prediction=pred,target=float(y),anchor_nominal=base,revision=float(pred-cb),error_before=float(abs(cb-y)),error_after=float(abs(pred-y)),loss_delta=float(abs(pred-y)-abs(cb-y)),outcome=label(abs(pred-y)-abs(cb-y)),group=links[c]['classifications']['2023']['composition'],reference_errors=references,numeric_checks=checks,catboost_prose_amount=cited,catboost_prose_amount_matches=None if cited is None else bool(abs(cited-cb)<=1),judgment=q))
 def summarize(selected):
  cs=[z for z in cells if z['case_id'] in selected];w=np.array([z['weight'] for z in cs]);d=np.array([z['loss_delta'] for z in cs]);rev=np.array([z['revision'] for z in cs]);w=w/w.sum()
  outcomes={}
  for t in [1e-6,1,1000,10000]:
   labs=[label(v,t) for v in d];changed=abs(rev)>t
   outcomes[str(t)]={'counts':dict(Counter(labs)),'equal_household_fraction':{k:float(sum(w[i] for i,s in enumerate(labs) if s==k)) for k in ['improved','worsened','unchanged']},'changed_fraction':float(w[changed].sum()),'improved_among_changed':float(w[changed & (d < -t)].sum()/w[changed].sum()) if changed.any() else None}
  hh=[]
  for c in selected:
   z=[v for v in cs if v['case_id']==c];hh.append(np.mean([v['loss_delta'] for v in z]))
  return {'households':len(selected),'responses':sum(len(draws[c]) for c in selected),'cells':len(cs),'catboost_mae':float(sum(z['error_before']*v for z,v in zip(cs,w))),'assisted_mae':float(sum(z['error_after']*v for z,v in zip(cs,w))),'delta_mae':float(d@w),'household_delta':stats(hh),'household_outcomes':dict(Counter(label(v) for v in hh)),'gross_improvement_per_item':float((-np.minimum(d,0))@w),'gross_deterioration_per_item':float(np.maximum(d,0)@w),'thresholds':outcomes}
 complete=[c for c in ids if len(draws[c])==3]
 report={'unit':'2023 KRW/month','scope':'Development; historical controls; no new API calls; all98 retained, 2 unknown responses not imputed','hashes':hashes,'all98':summarize(ids),'complete96':summarize(complete),'by_item':{},'by_group':{},'dispersion':{},'automatic_audit':{}}
 for item in ITEMS.values():
  z=[v for v in cells if v['item']==item];byhh={c:[v for v in z if v['case_id']==c] for c in ids};ds=[np.mean([v['loss_delta'] for v in byhh[c]]) for c in ids]
  report['by_item'][item]={'delta_mae':stats(ds),'catboost_mae':float(np.mean([byhh[c][0]['error_before'] for c in ids])),'assisted_mae':float(np.mean([np.mean([v['error_after'] for v in byhh[c]]) for c in ids])),'outcomes':{k:float(sum(v['weight'] for v in z if v['outcome']==k)/98) for k in ['improved','worsened','unchanged']}}
 for g in sorted({z['group'] for z in cells}):report['by_group'][g]=summarize([c for c in ids if links[c]['classifications']['2023']['composition']==g])
 # SD across household mean predictions differs from mean per-repeat household SD.
 for cohort in [ids,complete]:
  name='all98' if len(cohort)==98 else 'complete96';A=np.array([sum(xs[c]['past_2022']['consumption']['items'].values())*b.factor(2022) for c in cohort]);Y=np.array([ys[c].sum() for c in cohort]);o={'actual_change':stats(Y-A)}
  for model,dd in [('catboost',{c:{0:cat[c]} for c in cohort}),('llm_v61',old),('catboost_llm',draws)]:
   arr=[np.array(list(dd[c].values())) for c in cohort];means=np.array([v.sum(axis=1).mean() for v in arr]);o[model]={'change_of_household_mean':stats(means-A),'repeat_total_sd_across_households':None if model=='catboost' else stats([v.sum(axis=1).std(ddof=1) for v in arr]),'repeat_item_sd_mean_across_households':None if model=='catboost' else stats([v.std(axis=0,ddof=1).mean() for v in arr]),'mean_per_repeat_between_household_change_sd':float(np.stack([v.sum(axis=1) for v in arr]).__sub__(A[:,None]).std(axis=0,ddof=1).mean()) if len({len(v) for v in arr})==1 else None}
  report['dispersion'][name]=o
 # Top ranks at household-item level, each averaged over available repeats, never excluded.
 hi=[]
 for c in ids:
  for item in ITEMS.values():
   z=[v for v in cells if v['case_id']==c and v['item']==item];hi.append({'case_id':c,'item':item,**{k:float(np.mean([v[k] for v in z])) for k in ['error_before','error_after','loss_delta','revision']}})
 ranks={k:sorted(hi,key=lambda v:v[field],reverse=reverse)[:10] for k,field,reverse in [('largest_error','error_after',True),('largest_improvement','loss_delta',False),('largest_deterioration','loss_delta',True)]}
 selected=list(dict.fromkeys(v['case_id'] for k in ranks for v in ranks[k][:1]))
 # Blinded review packets: selected by rank but omit labels and target/error values.
 packets=[{'case_id':c,'repeat':repeat,'input':xs[c],'judgments':next(r['parsed']['reported_judgments']['2023'] for r in valid if r['case_id']==c and r['repeat']==repeat)} for c in selected for repeat in sorted(draws[c])]
 save(DEST/'review_packets_private.json',packets)
 save(DEST/'extremes_private.json',ranks)
 report['extremes']={k:{'top10_count':len(v),'top10_delta_mae_contribution':sum(z['loss_delta'] for z in v)/98/12,'note':'Descriptive ranking; these cells remain in overall scores'} for k,v in ranks.items()}
 report['automatic_audit']={'responses':len(valid),'items':len(cells),'reference_count':refcount,'reference_errors':refbad,'reference_error_items':sum(bool(v['reference_errors']) for v in cells),'numeric_error_counts':dict(numeric),'stored_strict_fact_mismatch_responses_by_field':dict(facts),'stored_fact_warning':'Exact schema/value comparison; mismatch is not a verified false factual claim. Scalar/list and naming variants can fail.','catboost_amount_extracted':sum(v['catboost_prose_amount'] is not None for v in cells),'catboost_amount_mismatch_over_1won':sum(v['catboost_prose_amount_matches'] is False for v in cells),'semantic_review':'Automated checks do not grade free-prose semantics or prove information use; separate selected review.'}
 # Supplement exact-contract checks without rewriting source/parser or claiming semantics.
 ref_triage=[]
 for v in cells:
  x=xs[v['case_id']]
  for ref in v['reference_errors']:
   path=ref.get('경로',ref.get('path'));value=ref.get('값',ref.get('value'));actual=None;kind='unresolved'
   try:
    actual=resolve(x,path)
    if 'path' in ref and value==actual:kind='english_key_alias_only'
    elif type(value) in (int,float) and type(actual) in (int,float) and value==actual:kind='numeric_type_only'
    elif isinstance(value,str) and isinstance(actual,str) and actual==value+'주택':kind='housing_label_abbreviation'
    else:kind='value_mismatch'
   except (ValueError,KeyError,IndexError,TypeError):
    revised=path.replace('/reported_grade/','/education_at_interview/reported_grade/').replace('/realized_2023_income/transfers','/realized_2023_income/components_krw/transfers')
    if '/members/4/' in revised:revised=revised.replace('/members/4/','/members/3/')
    try:
     candidate=resolve(x,revised)
     if candidate==value:kind='invalid_path_value_supported_at_explicit_alternative';actual=candidate
    except (ValueError,KeyError,IndexError,TypeError):pass
   ref_triage.append({'case_id':v['case_id'],'repeat':v['repeat'],'item':v['item'],'reference':ref,'source_value':actual,'kind':kind})
 save(DEST/'reference_triage_private.json',ref_triage)
 report['automatic_audit']['reference_triage']=dict(Counter(v['kind'] for v in ref_triage))
 report['automatic_audit']['direction_key_typo_supported']=sum(v['judgment'].get('变化방향')==('증가' if v['prediction']>v['anchor_nominal'] else '감소' if v['prediction']<v['anchor_nominal'] else '유지') for v in cells if not v['numeric_checks']['direction'])
 report['numeric_revision_patterns']={}
 for name,predicate in [('toward_prior_nominal',lambda v:abs(v['prediction']-v['anchor_nominal'])<abs(v['catboost']-v['anchor_nominal'])-1),('away_from_prior_nominal',lambda v:abs(v['prediction']-v['anchor_nominal'])>abs(v['catboost']-v['anchor_nominal'])+1),('catboost_overpredicts',lambda v:v['catboost']>v['target']+1),('catboost_underpredicts',lambda v:v['catboost']<v['target']-1)]:
  z=[v for v in cells if predicate(v)];w=sum(v['weight'] for v in z)
  report['numeric_revision_patterns'][name]={'cells':len(z),'household_weighted_fraction':w/98/12,'delta_mae_contribution':sum(v['loss_delta']*v['weight'] for v in z)/98/12,'mean_delta_within_selected_cells':sum(v['loss_delta']*v['weight'] for v in z)/w,'note':'Numerical association, not evidence of stated reason or causation'}
 report['selected_review_packet']={'households':len(selected),'responses':len(packets),'items':len(packets)*12,'selection':'Top household-item mean absolute error, improvement and deterioration; deduplicated households; all available repeats and all12 items. Nonrepresentative.'}
 prior=json.loads((OUT/'analysis_completed/comparison.json').read_text())
 assert np.isclose(report['all98']['assisted_mae'],prior['available_draw_sensitivity']['catboost_llm']['item_mae'])
 assert np.isclose(report['complete96']['assisted_mae'],prior['models']['catboost_llm']['item_mae'])
 assert np.isclose(sum(v['delta_mae']['mean'] for v in report['by_item'].values())/12,report['all98']['delta_mae'])
 assert np.isclose(sum(v['delta_mae']*v['households'] for v in report['by_group'].values())/98,report['all98']['delta_mae'])
 assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
 (DEST/'cells_private.jsonl').write_text(''.join(json.dumps(v,ensure_ascii=False)+'\n' for v in cells))
 save(DEST/'summary.json',report);save(ROOT/'docs/evidence/catboost_llm_revision_audit_2026_10_24.json',report)
 print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
