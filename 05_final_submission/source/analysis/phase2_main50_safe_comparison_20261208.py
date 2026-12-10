"""Read-only matched C comparison; no optimization/provider calls."""
import json,hashlib,statistics as st
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/phase2_main50_safe_comparison_20261208'
def dist(v):
 return dict(n=len(v),mean=st.mean(v),median=st.median(v),sd=st.stdev(v),positive=sum(x>1e-6 for x in v),negative=sum(x< -1e-6 for x in v),zero=sum(abs(x)<=1e-6 for x in v))
def main():
 hashes={}
 def read(p):
  p=ROOT/p;b=p.read_bytes();hashes[str(p.relative_to(ROOT))]=hashlib.sha256(b).hexdigest();return json.loads(b)
 mapping=read('outputs/phase2_main50_comparison_audit_20261130/households_private.json')
 audits=read('outputs/phase2_main50_comparison_audit_20261130/summary.json')
 llms=read('outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json')
 bms=read('outputs/phase2_benchmark590_final_aggregate_20261119/monthly_paths_private.json')
 bmmetrics=read('outputs/phase2_benchmark590_final_aggregate_20261119/household_metrics_private.json')
 assert audits['status']=='PASS_SHARED_LEDGER_RESTRICTED_COMPARATOR'
 llm={p['household']:p for p in llms if p['condition']=='C'};bm={p['record_id']:p for p in bms};met={p['record_id']:p for p in bmmetrics}
 assert len(mapping)==len(llm)==50 and len({p['record_id'] for p in mapping})==50
 pairs=[];months=[]
 for r in mapping:
  h=r['pilot_id'];rid=r['record_id'];a=llm[h];b=bm[rid]
  assert r['initial_state_equal'] and not r['replay_mismatches']
  assert a['completed_cycles']==24 and len(a['months'])==len(b['months'])==24
  initial=met[rid]['initial_financial_assets_krw']
  lm=[];bb=[]
  for i,(x,y) in enumerate(zip(a['months'],b['months']),1):
   assert x['month']==y['month']==i
   v=dict(consumption=x['consumption'],real_consumption=x['real_consumption'],net_deposit=x['deposit_in']-x['deposit_out'],assets=x['financial_assets_end'],cash=x['cash_end'],deposit=x['deposit_end'],etf=x['etf_end'])
   w=dict(consumption=y['consumption14_nominal_krw'],real_consumption=y['consumption14_real2023_krw'],net_deposit=y['deposit_net_transfer_krw'],assets=y['financial_assets_end_krw'],cash=y['cash_end_krw'],deposit=y['deposit_end_krw'],etf=y['etf_end_krw'])
   assert v['assets']==v['cash']+v['deposit']+v['etf'] and w['assets']==w['cash']+w['deposit']+w['etf']
   lm.append(v);bb.append(w);months.append(dict(household=h,month=i,llm=v,benchmark=w))
  def total(z):
   return dict(consumption=sum(x['consumption'] for x in z),real_consumption=sum(x['real_consumption'] for x in z),net_deposit=sum(x['net_deposit'] for x in z),assets=z[-1]['assets'],asset_change=z[-1]['assets']-initial,initial_assets=initial)
  v,w=total(lm),total(bb)
  assert abs(w['real_consumption']-met[rid]['consumption14_real2023_krw'])<1e-5
  pairs.append(dict(household=h,llm=v,benchmark=w,difference={k:v[k]-w[k] for k in v},llm_constant_nominal=len({x['consumption'] for x in lm})==1,benchmark_constant_nominal=len({x['consumption'] for x in bb})==1))
 stats={side:{k:dist([p[side][k] for p in pairs]) for k in pairs[0][side]} for side in ['llm','benchmark','difference']}
 monthly=[dict(month=m,**{side:{k:dist([p[side][k] for p in months if p['month']==m]) for k in months[0][side]} for side in ['llm','benchmark']}) for m in range(1,25)]
 counts={s:{'asset_increase':sum(p[s]['asset_change']>0 for p in pairs),'constant_nominal':sum(p[s+'_constant_nominal'] for p in pairs)} for s in ['llm','benchmark']}
 assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
 OUT.mkdir(exist_ok=True)
 for name,obj in [('pairs_private',pairs),('monthly_summary',monthly),('summary',dict(pairs=50,months=1200,stats=stats,counts=counts,paid_calls=0,new_optimization=0,source_unchanged=True,full_choice_equivalence=False)),('source_hashes_private',hashes)]:
  (OUT/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
 lines=['# 동일 50가구 C: LLM과 안전자산 비교모형','', '2026-12-08. 동일50가구를 기존식별자 매핑으로 짝지었다. 590가구 전체평균을 사용하지 않았다. 기존감사 초기상태50/50·공통장부1200일치 근거를 사용했고 이번에는 집계의 짝·월·자산합계·원본해시를 확인했다. 추가최적화/유료호출/원결과변경0.','', '기존 모형에는 ETF 선택이 없고 남는 자금을 예금에 두는 구현이다. LLM은 현금·예금·ETF 선택이 가능하다. 정보표현·계약 차이도 남는다. 따라서 아래 차이는 제한된 보조모형과의 기술적 차이이며 합리성 우열이나 사람 행동의 정답이 아니다.','', '## 전체 수준','', '| 지표 | LLM 평균 | 비교모형 평균 | 가구별 차이 중앙값(LLM−모형) |','|---|---:|---:|---:|']
 for k,label,scale in [('consumption','명목 소비 월환산',240000),('real_consumption','실질 소비 월환산',240000),('net_deposit','24개월 순예금이체',10000),('initial_assets','초기 금융자산',10000),('assets','기말 금융자산',10000),('asset_change','금융자산 증감',10000)]:
  lines.append(f"| {label}(만원) | {stats['llm'][k]['mean']/scale:.2f} | {stats['benchmark'][k]['mean']/scale:.2f} | {stats['difference'][k]['median']/scale:.2f} |")
 lines += ['', '실질소비는2023가격. 월환산은24개월누적÷24. 예금이체는총저축과다르며, 금융자산은현금+예금+ETF평가액으로 부채·미납차감순자산이아니다.','', '## 시간 경로','', '| 월 | LLM 실질소비 | 모형 실질소비 | LLM 금융자산 | 모형 금융자산 |','|---|---:|---:|---:|---:|']
 for m in [1,6,7,12,13,24]:
  r=monthly[m-1];lines.append('| '+str(m)+' | '+' | '.join(f"{r[s][k]['mean']/10000:.2f}" for k in ['real_consumption','assets'] for s in ['llm','benchmark'])+' |')
 lines += ['', '단위는가구당평균만원. 소비는해당월실질액,자산은해당월말명목잔액.','', '## 가구별 방향','']
 for k in ['real_consumption','assets']:
  r=stats['difference'][k];lines.append(f"- {k}: LLM이더높음{r['positive']}/50, 낮음{r['negative']}/50, 동일{r['zero']}/50.")
 lines += [f"- 금융자산증가: LLM{counts['llm']['asset_increase']}/50, 모형{counts['benchmark']['asset_increase']}/50.",f"- 24개월명목총소비동일: LLM{counts['llm']['constant_nominal']}/50, 모형{counts['benchmark']['constant_nominal']}/50.",'','모형의 완만한 경로는 목적함수·시간선호·마감가치·선택제약의 산물이며 실제사람이따를경로라는뜻이아니다. LLM의소비유지도단독으로계획고착을입증하지않는다. 안전자산모형의ETF0은투자회피발견이아니다.','','재현: `analysis/phase2_main50_safe_comparison_20261208.py`. 평균·중앙값·표준편차·증감개수는 출력summary.json, 개별짝은private파일에보존.']
 (ROOT/'research/phase2_main50_safe_comparison_20261208.md').write_text('\n'.join(lines).replace('동일','동일')+'\n')
 print('\n'.join(lines))
if __name__=='__main__':main()
