"""Final offline audit. Reads saved fits, never scores evaluation labels or calls provider."""
import json,hashlib,subprocess,sys
from pathlib import Path
from collections import Counter
import numpy as np
from prepare_b839_oof_20261027 import ROOT,OUT,PARAMS,read,save,sha,lines,b
from household_decision_v2 import ITEMS,anchor

def main():
 prep=json.loads((OUT/'preparation.json').read_text())
 for n,h in prep['files'].items():assert sha(OUT/n)==h
 roles=read(OUT/'folds_private.jsonl');rm={r['case_id']:r for r in roles}
 xs={r['case_id']:r['model_input'] for r in read(OUT/'inputs_private.jsonl')}
 expected={(c,y) for c,x in xs.items() for y in x['target_years']}
 fits={}
 for name in PARAMS:
  dest=OUT/name;complete=json.loads((dest/'complete.json').read_text());p=dest/'predictions_private.jsonl'
  assert sha(p)==complete['prediction_sha256'];pred=read(p)
  assert len(pred)==len(expected) and {(r['case_id'],r['year']) for r in pred}==expected
  for r in pred:
   assert r['fold']==rm[r['case_id']]['fold'] and r['family']==rm[r['case_id']]['family']
   v=np.array(r['prediction_real2023']);assert v.shape==(12,) and np.isfinite(v).all() and (v>=0).all()
  audits=[]
  for f in range(5):
   a=json.loads((dest/f'fold{f}_audit.json').read_text());assert a['family_overlap']==0 and a['training_families']==596 and a['evaluation_families']==149
   assert a['model_sha256']==sha(dest/f'fold{f}_model_private.joblib')
   assert a['predictions_sha256']==sha(dest/f'fold{f}_predictions_private.jsonl');audits.append(a)
  fits[name]={'completed_folds':5,'prediction_rows':len(pred),'all_train_test_family_overlap':0,'saved_model_reload_checks':'PASS','fixed_parameter':PARAMS[name]}
 # Frozen observed-anchor baseline, no regression fit.
 persist=[]
 for r in roles:
  x=xs[r['case_id']];a=anchor(x)
  for y in x['target_years']:
   persist.append(dict(**r,year=y,prediction_real2023=[a['items'][label]*b.factor(a['reference_year']) for label in ITEMS.values()]))
 lines(OUT/'persistence_predictions_private.jsonl',persist)
 m=json.loads((OUT/'requests/manifest.json').read_text())
 for n,h in m['files'].items():assert sha(OUT/'requests'/n)==h
 subprocess.run([sys.executable,str(Path(__file__).with_name('test_b839_preflight_20261027.py'))],check=True)
 deps=[Path(__file__).with_name(n) for n in ['run_b839_20261027.py','prepare_b839_oof_20261027.py','build_b839_requests_20261027.py','score_b839_20261027.py','v6_format_recovery2_20261020.py','household_decision_v2.py','korean_household_v2.py','korean_contract_v2.py','compare_v6_newcohort_baselines_20261020.py','extend_v6_baselines_20261020.py']]+[ROOT/'code/phase1_rag_llm/deepseek_observable_transport_v1.py']
 audit={'status':'OFFLINE_READY_AWAITING_SCOPE_AND_BUDGET_APPROVAL','events':839,'families':745,'event_years':1021,'requested_years_per_event':prep['target_year_count_distribution'],'fold_families':prep['families_per_fold'],'fold_events':prep['events_per_fold'],'baseline_fits':fits,'persistence_rows':len(persist),'requests_prepared':1678,'new_api_calls':0,'extra_repetitions_scheduled':0,'approval_file_exists':(OUT/'launch_approval.json').exists(),'offpeak_only':True,'concurrency':8,'output_tokens':32768,'reasoning':'high','budget_options_usd':{'basic_conservative_reservation':m['offpeak_no_cache_conservative_reservation_usd']['llm'],'both_conservative_reservation':m['total_reservation_usd'],'both_proposed_cap':m['suggested_cap_usd']},'checks':{'input_source_hashes':'PASS','full27wave_family_links':'PASS','no_test_family_in_fit':'PASS','training_only_preprocessing':'PASS','prediction_reload':'PASS','basic_hybrid_observed_inputs_identical':'PASS','no_target_consumption_in_payload':'PASS','real2023_to_nominal_roundtrip':'PASS','all_requests_synthetic_schema':'PASS','seven_operational_tests':'PASS'},'limitations':['Previous development exposure exists; historical fixed settings reused, no pristine untouched evaluation claim.','Past and target-year realized information are allowed by conditional reconstruction design; not prospective forecast or causal effect.','Target-year count is one or two depending on existing eligibility, no new years silently added.','Some households have multiple events; primary aggregation equal families, then equal events and years.','100-event repeat subset not fixed or scheduled.','Input-byte budget is a conservative planning proxy, not actual charge estimate.','No live provider connectivity/credential probe; offline checks do not prove live response quality.'],'dependencies':{str(p.relative_to(ROOT)):sha(p) for p in deps},'request_manifest_sha256':sha(OUT/'requests/manifest.json')}
 save(OUT/'final_audit.json',audit);save(ROOT/'docs/evidence/b839_final_preflight_20261027.json',audit)
 review={'launch_authorized':False,'max_cost_usd':m['suggested_cap_usd'],'max_calls':1678,'arms':['llm','catboost_llm'],'bundle_manifest_sha256':sha(OUT/'requests/manifest.json'),'dependencies':audit['dependencies'],'note':'Review proposal only. This file is not launch_approval.json. User budget/scope approval required; offpeak-only launch.'}
 save(OUT/'launch_review_proposal.json',review)
 lines_md=['# 1-B 본연구 전송 전 검토 — 2026-10-27','','상태: 오프라인 준비 완료. API 전송 0. 단독·혼합형 모두 준비했으며 최종실행범위·예산 승인 후 오프피크에만 실행한다.','',f"대상745가족839사건,1021사건-연도. 1개년657사건/2개년182사건. 실직연도Y 또는Y+1의 기존적격연도만 사용한다. 각fold149가족,사건수{prep['events_per_fold']}. 각평가가족의전체사건을학습에서제외한다.",'','기준선: CatBoost/Ridge/Lasso/중앙값회귀/RF-MAE/RF-MSE/GBM-MAE 각5fold 완료; 전년실질소비유지 별도. 역사적개발설정을고정하고새평가성적으로튜닝하지않음. 과거개발노출을지운독립최종시험은아니다.','', '입력: 기존실현소득·고용경로조건부재현. 대상연도관측소비및새자산잔액입력없음. 단독과혼합은관측입력동일,혼합에만해당가족제외CatBoost예측추가. CatBoost실질2023예측을해당연도명목원으로환산하여제공·왕복검사PASS.','', '프롬프트: 기존B내용유지,18개사실필드라는고정문구를실제지정필드로정정하고두평가연도표현을각지정연도로정정. 새B혼합추가문은Y−1관측기준유지,예측유지/수정선택및이유설명. A용2022/2023고정문구재사용안함.','', f"단독839요청 예약{m['offpeak_no_cache_conservative_reservation_usd']['llm']:.6f}USD,두조건1678요청 예약{m['total_reservation_usd']:.6f}USD,제안상한{m['suggested_cap_usd']}USD. 출력32768/high/8동시/오프피크660초보호/자동재시도0. 바이트기반보수적예약이며실청구예상아님.",'', '실행보호: 별도승인파일·번들/의존해시검사,프로세스락,전송전fsync저널,응답별즉시기록,수신불명재호출금지,오류시배치완료후중단,STOP_AFTER_BATCH/SIGTERM배치완료후중단. 실제API/인증검사는하지않았으며실제응답품질은오프라인검사로보장못함.','', '평가: 전체첫응답의가족동일가중주분석,사건동일가중민감도. 공통가용사건비교와조건별결측률보고,결측0대치금지. 추가반복은주분석평균에섞지않으며표본크기미확정. 반복부분표본은결과기반선정금지.','', '검증: 원본해시·가족연결·35개fold분리및저장모형재예측·1678합성요청·1021물가왕복·운영/채점7검사PASS. 기존명부/모형/응답불변.','', '집계: docs/evidence/b839_final_preflight_20261027.json. 상세가구명부·입력·예측·모형은outputs/phase1_evaluation_v1/b839_oof_20261027에로컬보관.']
 (ROOT/'research/b839_final_preflight_2026_10_27.md').write_text('\n'.join(lines_md)+'\n')
 print(json.dumps({k:v for k,v in audit.items() if k not in ['dependencies','baseline_fits']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
