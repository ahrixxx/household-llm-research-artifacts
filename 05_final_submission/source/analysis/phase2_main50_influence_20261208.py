"""Offline household influence checks; no experiment changes or API calls."""
import hashlib,json,statistics as st
from pathlib import Path
from itertools import combinations
from phase2_main50_sensitivity46_20261208 import values
R=Path(__file__).resolve().parents[1]
S=R/'outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json'
O=R/'outputs/phase2_main50_influence_20261208'
def summary(v):
 return dict(n=len(v),mean=st.mean(v),median=st.median(v),positive=sum(x>1e-7 for x in v))
def main():
 raw=S.read_bytes();sha=hashlib.sha256(raw).hexdigest();ps=json.loads(raw)
 assert len(ps)==200 and all(len(p['months'])==24 and p['completed_cycles']==24 for p in ps)
 ix={(p['household'],p['condition']):values(p) for p in ps};ids=sorted({h for h,c in ix});assert len(ids)==50 and len(ix)==200
 result={}
 for a,b in combinations(['B','C','D0','D1'],2):
  result[b+'-'+a]={}
  for metric,scale in [('real_consumption',240000),('financial_assets_end',10000),('net_deposit_transfer',10000)]:
   x=[(h,(ix[h,b][metric]-ix[h,a][metric])/scale) for h in ids]; ordered=sorted(x,key=lambda z:(z[1],z[0]));absolute=sorted(x,key=lambda z:(abs(z[1]),z[0]))
   loo=[st.mean(v for h,v in x if h!=removed) for removed in ids]
   result[b+'-'+a][metric]={'full':summary([v for h,v in x]),'leave_one_out_min':min(loo),'leave_one_out_max':max(loo),'leave_one_out_sign_changes':sum((v>0)!=(st.mean(z for h,z in x)>0) for v in loo),'without_largest5':summary([v for h,v in ordered[:-5]]),'without_largest10':summary([v for h,v in ordered[:-10]]),'trim5_each_tail':summary([v for h,v in ordered[5:-5]]),'without_absolute5':summary([v for h,v in absolute[:-5]])}
 old=json.loads((R/'outputs/phase2_main50_sensitivity46_20261208/results.json').read_text())['results']['full50']['pairs']
 for pair in result:
  assert abs(result[pair]['real_consumption']['full']['mean']-old[pair]['real_consumption']['mean']/240000)<1e-8
 assert hashlib.sha256(S.read_bytes()).hexdigest()==sha
 O.mkdir(exist_ok=True);(O/'summary.json').write_text(json.dumps({'source_sha256':sha,'source_unchanged':True,'paid_calls':0,'pairs':result},ensure_ascii=False,indent=2))
 lines=['# 가구별 영향도와 소비 차이 민감도','','2026-12-08. 동일50가구4조건24개월의 기존 결과만 사용. 50가구를 주분석에 유지하며 아래 제외는 사후 기술적 진단이다. 새로운 LLM 반복이나 전국 대표성 검증이 아니다.','', '## 실질 소비 차이','', '단위: 2023년 가격, 24개월 누적차이÷24, 만원. 한 가구 제외 범위는 가능한50개 제외 결과의 최솟값~최댓값이며 신뢰구간이 아니다. 상위는 각 비교의 양의 방향으로 차이가 큰 가구이고, 절대차이 상위는 양·음 모두 포함한다.','', '| 비교 | 전체50 | 한 가구 제외 범위 | 상위5 제외 | 상위10 제외 | 양끝5씩 제외 | 절대차이 상위5 제외 |','|---|---:|---:|---:|---:|---:|---:|']
 for pair,r in result.items():
  d=r['real_consumption'];lines.append(f"| {pair} | {d['full']['mean']:.2f} | {d['leave_one_out_min']:.2f}~{d['leave_one_out_max']:.2f} | "+' | '.join(f"{d[k]['mean']:.2f}" for k in ['without_largest5','without_largest10','trim5_each_tail','without_absolute5'])+' |')
 lines+=['','## 금융지표의 한 가구 제외 점검','','단위: 가구당24개월 누적 순예금이체 또는 기말 금융자산 차이, 명목 만원. 순예금이체는 입금−인출이며 저축 전체가 아니다. 금융자산은 현금+예금+ETF, CBDC나 부채·미납 차감 순자산이 아니다.','','| 비교 | 기말 금융자산 전체 | 한 가구 제외 범위 | 순예금이체 전체 | 한 가구 제외 범위 |','|---|---:|---:|---:|---:|']
 for pair,r in result.items():
  cells=[]
  for metric in ['financial_assets_end','net_deposit_transfer']:
   d=r[metric];cells.extend([f"{d['full']['mean']:.2f}",f"{d['leave_one_out_min']:.2f}~{d['leave_one_out_max']:.2f}"])
  lines.append('| '+pair+' | '+' | '.join(cells)+' |')
 lines+=['','## 핵심 결과','','여섯 소비 비교 모두 어느 한 가구를 빼더라도 평균 부호가 유지된다. D1−C는 증가 상위5가구 제외 시13.38→5.75만원, 상위10 제외 시0.24만원으로 크기가 크게 줄어든다. 양끝5씩 제외한13.66만원은 전체와 비슷하다. D1−D0는 상위10 제외 후에도6.46만원 양수다. 현금조건의 기말 금융자산 우위는 한 가구 제외에 유지되지만 D1−D0 순예금이체는−15.46~+30.22만원으로 부호가 바뀌므로 차이의 방향을 강하게 주장하지 않는다.','','## 해석 기준','','일부 가구 제외 후 부호가 유지되는 것은 해당 제외 방식에 대한 안정성이다. 정책의 인과효과·초기계획 변동 제거·설명 오류 무영향을 뜻하지 않는다. 양의 상위만 제외하면 의도적으로 증가 기여를 제거하므로 양끝 대칭 제외와 함께 해석한다. 이 분석을 근거로 불편한 가구를 주분석에서 삭제하지 않는다.','','기존50가구 집계 평균 재현 및 원본 해시 불변 검증 통과. 재현: analysis/phase2_main50_influence_20261208.py. 결과: outputs/phase2_main50_influence_20261208/summary.json.']
 (R/'research/phase2_main50_influence_20261208.md').write_text('\n'.join(lines)+'\n');print('\n'.join(lines))
if __name__=='__main__':main()
