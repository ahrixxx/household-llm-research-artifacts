"""Offline B839 preparation and grouped OOF fits. No provider or credential access."""
import sys,json,hashlib,collections,copy
from pathlib import Path
import numpy as np
import joblib
from threadpoolctl import threadpool_limits
ROOT=Path(__file__).resolve().parents[2]
import extend_v6_baselines_20261020 as ext
b=ext.base
from household_decision_v2 import ITEMS,messages,synthetic,parse,anchor,facts
OUT=ROOT/'outputs/phase1_evaluation_v1/b839_oof_20261027'
SOURCE=b.SOURCE
read=b.read;save=b.save;lines=b.lines;sha=b.sha
PARAMS={'catboost_mae':4,'ridge':10000.,'lasso':1.,'median_l1':.1,'rf_mae':10,'rf_mse':2,'gbm_mae':7}
def prepare():
 assert not OUT.exists()
 p=Path(__file__).with_name('audit_phase1b_sample_capacity_20261026.py');ns={'__file__':str(p),'__name__':'audit'}
 exec(compile(p.read_text().split('current_a=')[0],str(p),'exec'),ns)
 links,xs,pr=ns['links'],ns['xs'],ns['protected'];excluded=pr['excluded_jobloss_income']|pr['permanent_income_exclusion']
 ids=sorted(c for c,r in links.items() if r['family'] not in excluded)
 fs=sorted({links[c]['family'] for c in ids},key=lambda f:hashlib.sha256(('B839-family5-20261027:'+f).encode()).hexdigest())
 assert len(ids)==839 and len(fs)==745
 fm={f:i%5 for i,f in enumerate(fs)};roles=[{'case_id':c,'family':links[c]['family'],'fold':fm[links[c]['family']]} for c in ids]
 # Same observed inputs as approved historical conditional contract.
 inputs=[{'case_id':c,'model_input':xs[c]} for c in ids]
 manifest=json.loads((SOURCE/'manifest.json').read_text())
 for name,h in manifest['files'].items():assert sha(SOURCE/name)==h
 scans=collections.Counter();forbidden={'pid','hhid','family','case_id','observed_output','targets','prediction'}
 def walk(x):
  if isinstance(x,dict):
   assert not (set(x)&forbidden)
   for v in x.values():walk(v)
  elif isinstance(x,list):
   for v in x:walk(v)
 for c in ids:
  x=xs[c];walk(x);assert x['target_years'] and len(set(x['target_years']))==len(x['target_years'])
  assert all(y in [x['event_year'],x['event_year']+1] for y in x['target_years'])
  assert all(p['reference_year']<x['event_year'] for p in x['past_observations'])
  assert anchor(x)['reference_year']==x['event_year']-1
  assert {z['reference_year'] for z in x['supplied_realized_household_income']}>=set(x['target_years'])
  assert {z['평가연도'] for z in x['목표연도 가구상태']}==set(x['target_years'])
  assert all('assets' not in z['관측상태'] for z in x['목표연도 가구상태'])
  p=parse(json.dumps(synthetic(x),ensure_ascii=False),x)
  assert all(p['facts_match'].values()) and not p['reference_errors'] and not p['judgment_structure_errors']
  scans[str(len(x['target_years']))]+=1
 OUT.mkdir();lines(OUT/'inputs_private.jsonl',inputs);lines(OUT/'folds_private.jsonl',roles)
 # Targets are retained in a separate local file; never in requests.
 targets=[r for r in read(SOURCE/'1b/targets.jsonl') if r['case_id'] in set(ids)]
 assert len(targets)==839;lines(OUT/'targets_private.jsonl',targets)
 prompt=Path(__file__).with_name('household_decision_1b_v2_target_state.txt').read_text().replace('두 평가연도 모두','지정된 각 평가연도 모두').replace('지정된 18개 필드','입력에서 지정된 사실확인필드')
 (OUT/'prompt_basic.txt').write_text(prompt)
 add='''통계모형의 예측을 참고하는 추가 조건
- 통계모형예측은 이 평가가족 전체를 제외한 다른 가족으로 학습한 CatBoost의 지정 연도별 12항목 예측이다. 실제 관측 소비나 정답이 아니며 틀릴 수 있다.
- 각 연도·항목의 예측을 제공된 가구 정보와 불확실성에 따라 유지하거나 수정하라. 어느 쪽도 의무가 아니다.
- 기준연도·기준소비액은 계속 실직 전년도(Y−1)의 실제 소비다. CatBoost 예측으로 기준을 대체하지 말라.
- 기존 크기판단근거 필드에 CatBoost 예측을 유지 또는 수정한 이유를 간결하게 설명하라. 별도 출력 필드는 추가하지 말라.
- 통계모형예측은 모형 추정치로 구분해 인용하라. 예측액은 각 평가연도의 명목 원/월평균이다.
'''
 (OUT/'prompt_hybrid_addendum.txt').write_text(add)
 config={'status':'OFFLINE_PREPARED_NOT_AUTHORIZED_TO_SEND','events':839,'families':745,'outer_folds':5,'families_per_fold':[sum(v==i for v in fm.values()) for i in range(5)],'events_per_fold':[sum(r['fold']==i for r in roles) for i in range(5)],'target_year_count_distribution':dict(scans),'target_year_rows':sum(len(xs[c]['target_years']) for c in ids),'fixed_parameters':PARAMS,'parameter_policy':'Frozen historical development settings; no tuning on new outer-test scores. Historical development exposure exists, not pristine confirmatory evaluation.','weighting':'Equal families, equal eligible events within family, equal requested years within event; also report event-weighted sensitivity','new_api_calls':0,'repeat_plan':{'all_events':1,'additional_subset_size':None,'additional_subset_repeats_if_selected':2},'sources':{str(SOURCE/n):h for n,h in manifest['files'].items()},'raw_linkage_sources':ns['raw_sources'],'files':{p.name:sha(p) for p in OUT.iterdir()},'notes':['Same household observed inputs; only prompt fixed-count wording generalized (18 fields -> declared fields; two years -> requested years).','Retrospective conditional task: supplied target-year income and state allowed; not prospective or causal estimation.','Previous pilot responses not reused as new primary run. Repetition subset selection remains pending; do not select based on errors.']}
 save(OUT/'preparation.json',config);print(json.dumps({k:v for k,v in config.items() if k not in ['sources','raw_linkage_sources','files']},ensure_ascii=False),flush=True)
def fit(name):
 prep=json.loads((OUT/'preparation.json').read_text())
 for n,h in prep['files'].items():assert sha(OUT/n)==h
 roles=read(OUT/'folds_private.jsonl');xs={r['case_id']:r['model_input'] for r in read(OUT/'inputs_private.jsonl')};ys={r['case_id']:r['observed_output'] for r in read(OUT/'targets_private.jsonl')}
 rows=[dict(**r,year=y) for r in roles for y in xs[r['case_id']]['target_years']]
 features=[b.feature_row(xs[r['case_id']],r['year']) for r in rows]
 Y=np.array([[next(v for v in ys[r['case_id']]['years'] if v['reference_year']==r['year'])['items'][k]*b.factor(r['year'])/10000 for k in ITEMS] for r in rows]);assert np.isfinite(Y).all() and (Y>=0).all()
 dest=OUT/name;dest.mkdir(exist_ok=True);out=[]
 for f in range(5):
  p=dest/f'fold{f}_predictions_private.jsonl';mp=dest/f'fold{f}_model_private.joblib';rp=dest/f'fold{f}_audit.json'
  tr=[i for i,r in enumerate(rows) if r['fold']!=f];te=[i for i,r in enumerate(rows) if r['fold']==f]
  tf={rows[i]['family'] for i in tr};ef={rows[i]['family'] for i in te};assert not tf&ef and len(tf)==596 and len(ef)==149
  if rp.exists():
   audit=json.loads(rp.read_text());assert sha(p)==audit['predictions_sha256'] and sha(mp)==audit['model_sha256'];out+=read(p);continue
  model=ext.pipeline(name,PARAMS[name]);w=b.weights([rows[i] for i in tr]);w*=len(w)/w.sum()
  with threadpool_limits(limits=2):model.fit([features[i] for i in tr],Y[tr],model__sample_weight=w);raw=model.predict([features[i] for i in te])*10000
  assert raw.shape==(len(te),12) and np.isfinite(raw).all();pred=np.maximum(raw,0)
  joblib.dump(model,mp)
  # Reload prediction reproduction, no evaluation labels used to tune/fit.
  with threadpool_limits(limits=2):again=np.maximum(joblib.load(mp).predict([features[i] for i in te])*10000,0)
  assert np.allclose(pred,again,rtol=0,atol=1e-6)
  rr=[dict(**rows[i],prediction_real2023=v.tolist()) for i,v in zip(te,pred)];lines(p,rr);out+=rr
  save(rp,{'fold':f,'training_families':len(tf),'evaluation_families':len(ef),'family_overlap':0,'training_rows':len(tr),'evaluation_rows':len(te),'parameter':PARAMS[name],'parameter_selection':'fixed historical development setting, no current-test tuning','predictions_sha256':sha(p),'model_sha256':sha(mp),'clipped_negative_cells':int((raw<0).sum()),'reload_prediction_check':'PASS'})
  print(name,'fold',f+1,'/5 complete',flush=True)
 assert len(out)==len(rows) and len({(r['case_id'],r['year']) for r in out})==len(rows)
 lines(dest/'predictions_private.jsonl',out);save(dest/'complete.json',{'model':name,'rows':len(out),'events':839,'folds':5,'prediction_sha256':sha(dest/'predictions_private.jsonl'),'config':PARAMS[name]})
if __name__=='__main__':
 if sys.argv[1]=='prepare':prepare()
 else:
  import fcntl
  with (OUT/(sys.argv[1]+'.fit.lock')).open('a') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX)
   fit(sys.argv[1])
