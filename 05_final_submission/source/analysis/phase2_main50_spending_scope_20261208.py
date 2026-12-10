"""Offline expenditure-scope check; no paid calls or optimization."""
import json,hashlib,statistics as st
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/phase2_main50_spending_scope_20261208'
def main():
 hashes={}
 def read(p):
  p=ROOT/p if not p.is_absolute() else p;b=p.read_bytes();hashes[str(p.relative_to(ROOT))]=hashlib.sha256(b).hexdigest();return json.loads(b)
 pairs=read(Path('outputs/phase2_main50_safe_comparison_20261208/pairs_private.json'))
 paths=read(Path('outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json'))
 idx={p['household']:p for p in paths if p['condition']=='C'}
 mapping=read(Path('outputs/phase2_main50_comparison_audit_20261130/households_private.json'))
 bm={p['record_id']:p for p in read(Path('outputs/phase2_benchmark590_final_aggregate_20261119/household_metrics_private.json'))}
 assert all(bm[r['record_id']]['allowance_nominal_krw']==bm[r['record_id']]['gifts_donations_nominal_krw']==0 for r in mapping)
 ns={}
 for p in (ROOT/'outputs/phase2_main50_v53_live/records_prompt_v53_full_memory').glob('*/config/run.json'):
  cfg=read(p)
  if cfg['namespace']['condition']=='C': ns[cfg['namespace']['household']]=p.parents[1]
 assert len(ns)==len(pairs)==50
 rows=[]
 for p in pairs:
  h=p['household']; sums=dict(allowance=0,gifts=0,donations=0);realextra=0
  for m,x in enumerate(idx[h]['months'],1):
   c=read(ns[h]/f'execution/m{m:03d}.json')['data']['calculation'];br=c['other_cash_spending_breakdown_krw']
   assert set(br)==set(sums) and sum(br.values())==c['other_cash_spending_total_krw']==x['other_cash_spending']
   for k in sums:sums[k]+=br[k]
   realextra+=sum(br.values())*(1 if m<=12 else 111.59/114.18)
  extra=sum(sums.values());a=p['llm'];b=p['benchmark']
  rows.append(dict(household=h,**sums,other=extra,consumption=a['consumption'],benchmark_consumption=b['consumption'],combined=a['consumption']+extra,gap_before=b['consumption']-a['consumption'],gap_after=b['consumption']-a['consumption']-extra,real_gap_before=b['real_consumption']-a['real_consumption'],real_gap_after=b['real_consumption']-a['real_consumption']-realextra))
 means={k:st.mean(r[k] for r in rows) for k in rows[0] if k!='household'}
 summary=dict(n=50,means=means,gap_reduction_fraction=means['other']/means['gap_before'],llm_lower_before=sum(r['gap_before']>0 for r in rows),llm_lower_after=sum(r['gap_after']>0 for r in rows),equal_after=sum(r['gap_after']==0 for r in rows),median_gap_after=st.median(r['gap_after'] for r in rows),paid_calls=0,new_optimization=0,source_unchanged=True)
 assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
 OUT.mkdir(exist_ok=True)
 for name,obj in [('summary',summary),('households_private',rows),('source_hashes_private',hashes)]: (OUT/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
 lines=['# 별도 현금지출을 포함한 동일50가구 C 비교','', '2026-12-08. 기존 선택·집행을 바꾸지 않고 실제 집행된 용돈·경조사(선물)·기부를 합산했다. 비교모형의 대응 별도지출은 선정50가구 모두0임을 확인했다.','', '| 월환산 명목액, 가구당 평균 | 만원 |','|---|---:|']
 for k,label in [('consumption','LLM 생활소비'),('allowance','용돈'),('gifts','경조사·선물'),('donations','기부'),('other','별도 현금지출 합계'),('combined','LLM 생활소비+별도 현금지출'),('benchmark_consumption','비교모형 생활소비'),('gap_before','포함 전 격차(모형−LLM)'),('gap_after','포함 후 격차(모형−LLM)')]:lines.append(f'| {label} | {means[k]/240000:.2f} |')
 lines += ['',f"분류범위를 넓히면 원래 평균 격차의 {summary['gap_reduction_fraction']:.1%}가 산술적으로 줄어든다. 이는 소비 차이의 인과적 설명 비율이 아니다. LLM 지출이 더 낮은 가구는 {summary['llm_lower_before']}/50에서 {summary['llm_lower_after']}/50으로 변한다. 포함 후 동일가구는 {summary['equal_after']}/50이다.",f"포함 후 가구별 격차 중앙값의 월환산은 {summary['median_gap_after']/240000:.2f}만원. 실질 월환산 평균 격차는 {means['real_gap_before']/240000:.2f}→{means['real_gap_after']/240000:.2f}만원이다.",'', '용돈·경조사·기부를 생활소비14항목으로 재분류한 것이 아니다. 특히 가구 내 용돈은 최종소비와 중복 가능성이 있어 기존 장부상 별도 현금유출로만 합산한다. 이 표는 생활소비+해당 별도지출 범위이며 보험·부채·미납상환 등을 포함한 모든 현금유출은 아니다. 예금·ETF매입은 금융거래로 제외한다.','', '분류차이만으로 전체 격차가 해소되는지 확인한 보조표다. 동일효용/선택지 재최적화가 아니며, 기존모형이 별도지출을 선택하도록 바뀌었을 때의 결과를 예측하지 않는다. 미래 가정·할인계수·효용·ETF범위 차이의 영향은 여기서 분리되지 않는다.','', '검증: 50개 고유짝·1200개 집행의 별도지출 세부합=총액=기존월별집계 일치, 비교모형 별도지출0 확인, 읽은 원본 해시불변. 추가 유료호출·최적화0.','', '재현: `analysis/phase2_main50_spending_scope_20261208.py`. 결과: `outputs/phase2_main50_spending_scope_20261208/`.']
 text='\n'.join(lines).replace('별도','별도')+'\n';(ROOT/'research/phase2_main50_spending_scope_20261208.md').write_text(text);print(text)
if __name__=='__main__':main()
