"""Complete offline baseline predictions and approved five-repeat schedule; no calls/labels."""
import json,hashlib,gc,math
import numpy as np
import joblib
import a152_baselines_20261020 as a
from prepare_phase1a_final_candidate_20261024 import ROOT,OUT,read,sha,save,lines
from household_decision_v2 import ITEMS

def main():
 dest=OUT/'five_repeat_preparation';assert not dest.exists(),'Preserve prior preparation'
 original=json.loads((OUT/'manifest.json').read_text())
 for n,h in original['files'].items():assert sha(OUT/n)==h
 xs=read(OUT/'inputs.jsonl');dev=read(a.RUN/'inputs.jsonl');features=[a.feature(r['model_input'],2023) for r in xs];devfeatures=[a.feature(r['model_input'],2023) for r in dev]
 models={};outputs={};hashes={}
 for name in a.MODELS:
  path=a.OUT/name/'model_private.joblib';hashes[str(path.relative_to(ROOT))]=sha(path)
  model=joblib.load(path)
  before={r['case_id']:r['prediction_real2023'] for r in read(a.OUT/name/'predictions_private.jsonl')}
  replay=np.maximum(model.predict(devfeatures)*10000,0)
  assert np.allclose(replay,np.array([before[r['case_id']] for r in dev]),atol=1e-5,rtol=0),name
  pred=np.maximum(model.predict(features)*10000,0);assert pred.shape==(1000,12) and np.isfinite(pred).all()
  outputs[name]=[dict(case_id=r['case_id'],prediction_real2023=v.tolist()) for r,v in zip(xs,pred)]
  models[name]={'development_replay':152,'candidate_predictions':1000,'refit':False};del model;gc.collect();print('verified saved model',name,flush=True)
 outputs['persistence']=[dict(case_id=r['case_id'],prediction_real2023=[r['model_input']['past_2022']['consumption']['items'][label]*a.b.factor(2022) for label in ITEMS.values()]) for r in xs]
 oldcat={r['case_id']:r['prediction_real2023'] for r in read(OUT/'catboost_predictions_private.jsonl')}
 assert all(np.allclose(v['prediction_real2023'],oldcat[v['case_id']],atol=1e-6,rtol=0) for v in outputs['catboost_mae'])
 templates={arm:{r['case_id']:r for r in read(OUT/f'{arm}_request_templates_private.jsonl')} for arm in ['llm_v61','catboost_llm']}
 ix={r['case_id']:r['model_input'] for r in xs}
 for c,x in ix.items():
  basic=json.loads(templates['llm_v61'][c]['messages'][1]['content'])['가구입력'];mixed=json.loads(templates['catboost_llm'][c]['messages'][1]['content'])['가구입력'];cb=mixed.pop('통계모형예측')
  assert basic==mixed==x
  assert np.allclose([cb['항목별예측액'][k] for k in ITEMS.values()],oldcat[c],atol=0,rtol=0)
 schedule=[]
 for repeat in range(5):
  for c in sorted(ix,key=lambda c:hashlib.sha256(f'A-final:{repeat}:{c}'.encode()).hexdigest()):
   arms=['llm_v61','catboost_llm']
   if int(hashlib.sha256(f'arm-order:{repeat}:{c}'.encode()).hexdigest(),16)%2:arms.reverse()
   for arm in arms:
    t=templates[arm][c];reservation=(len(json.dumps(t['messages'],ensure_ascii=False).encode())+2048)*.3/1e6+32768*1.2/1e6
    schedule.append(dict(case_id=c,repeat=repeat,arm=arm,template_file=f'{arm}_request_templates_private.jsonl',messages_sha256=hashlib.sha256(json.dumps(t['messages'],sort_keys=True).encode()).hexdigest(),conservative_peak_reservation_usd=reservation))
 assert len(schedule)==len({(r['case_id'],r['repeat'],r['arm']) for r in schedule})==10000
 # Diagnostic using synthetic labels only: mean loss per response must not become loss of mean.
 assert np.mean(abs(np.array([0,200])-100))==100 and abs(np.mean([0,200])-100)==0
 f={r['family'] for r in read(OUT/'family_audit_private.jsonl')}
 bsplit=read(ROOT/'outputs/phase1_evaluation_v1/v6_newcohort_baselines_20261020/split_private.jsonl')
 cross={role:len(f&{r['family'] for r in bsplit if r['role']==role}) for role in sorted({r['role'] for r in bsplit})}
 dest.mkdir()
 for name,rs in outputs.items():lines(dest/f'{name}_predictions_private.jsonl',rs)
 lines(dest/'schedule_private.jsonl',schedule)
 settings=json.loads((a.RUN/'settings.json').read_text());settings.pop('max_cost_usd');settings.update(max_calls=10000,repeats=5,automatic_retries=0,concurrency=4,launch_authorized=False)
 save(dest/'settings_proposed.json',settings)
 report={'status':'FIVE_REPEAT_OFFLINE_PREPARED_NOT_LAUNCH_READY','approved_repeats':5,'candidate_households':1000,'llm_conditions':2,'planned_requests':10000,'family_specific_catboost_link_checks':1000,'paired_observation_input_checks':1000,'saved_statistical_models':models,'persistence_predictions':1000,'new_B_family_overlap_by_role':cross,'price_reference':{'date':'2026-10-24','url':'https://api-docs.deepseek.com/quick_start/pricing/','documented_model':'DeepSeek-V4.1-Flash-1017','peak_input_cache_miss_per_million':.3,'peak_output_per_million':1.2,'note':'No served-model probe performed; alias not immutable weights; recheck at launch'},'cost':{'conservative_peak_reservation_usd':sum(r['conservative_peak_reservation_usd'] for r in schedule),'all_offpeak_reservation_usd':sum(r['conservative_peak_reservation_usd'] for r in schedule)/2,'method':'UTF8 input bytes+2048 overhead used as conservative token proxy, 32768 output maximum, no cache savings, no retries; reservation estimate not actual expected bill or mathematically guaranteed bound','budget_approved':False},'api_calls':0,'final_targets_opened':False,'refits':0,'launch_authorized':False,'remaining':['Full historical cross-task exposure and phase2 family provenance reconciliation, not just current B split','Candidate sample final confirmation','Response-normalization/failure handling and final scorer integration tests','Predeclared inferential multiplicity and explanation sampling protocol','Budget and specific external transmission approval before launch'],'model_sha256':hashes,'source_manifest_sha256':sha(OUT/'manifest.json'),'files':{p.name:sha(p) for p in dest.iterdir()}}
 save(dest/'manifest.json',report);save(ROOT/'docs/evidence/phase1a_final_five_repeat_preparation_2026_10_24.json',report)
 print(json.dumps({k:v for k,v in report.items() if k not in ['model_sha256','files']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
