"""Offline household-level sensitivity; never changes experiment records."""
import json, hashlib, statistics as st
from itertools import combinations
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json'
OUT=ROOT/'outputs/phase2_main50_sensitivity46_20261208'
EXCLUDED={'main003','main025','main038','main041'}
C=['B','C','D0','D1']
def stats(v):
 return dict(n=len(v),mean=st.mean(v),median=st.median(v),sd=st.stdev(v),positive=sum(x>1e-7 for x in v),negative=sum(x< -1e-7 for x in v),zero=sum(abs(x)<=1e-7 for x in v))
def values(p):
 ms=p['months']; last=ms[-1]
 return {**{k:sum(m[k] for m in ms) for k in ['consumption','real_consumption','deposit_in','deposit_out','buy','sell']},'net_deposit_transfer':sum(m['deposit_in']-m['deposit_out'] for m in ms),'net_etf_purchase':sum(m['buy']-m['sell'] for m in ms),**{k:last[k] for k in ['financial_assets_end','cash_end','deposit_end','etf_end','arrears_end']}}
def main():
 raw=SRC.read_bytes(); sha=hashlib.sha256(raw).hexdigest(); ps=json.loads(raw)
 assert len(ps)==200 and len({(p['household'],p['condition']) for p in ps})==200
 assert all(len(p['months'])==24 and p['completed_cycles']==24 for p in ps)
 assert EXCLUDED <= {p['household'] for p in ps}
 result={}
 for label,subset in [('full50',ps),('exclude4',[p for p in ps if p['household'] not in EXCLUDED])]:
  idx={(p['household'],p['condition']):values(p) for p in subset}; ids=sorted({p['household'] for p in subset}); pairs={}
  for a,b in combinations(C,2):
   pairs[b+'-'+a]={k:stats([idx[h,b][k]-idx[h,a][k] for h in ids]) for k in next(iter(idx.values()))}
  cond={c:{'etf_buy_households':sum(any(m['buy_units']>0 for m in p['months']) for p in subset if p['condition']==c),'deposit_in_households':sum(any(m['deposit_in']>0 for m in p['months']) for p in subset if p['condition']==c),'arrears_end_households':sum(p['months'][-1]['arrears_end']>0 for p in subset if p['condition']==c)} for c in C}
  result[label]=dict(households=len(ids),pairs=pairs,conditions=cond)
 assert result['exclude4']['households']==46
 assert hashlib.sha256(SRC.read_bytes()).hexdigest()==sha
 OUT.mkdir(exist_ok=True)
 (OUT/'results.json').write_text(json.dumps(dict(source_sha256=sha,excluded=sorted(EXCLUDED),paid_calls=0,source_unchanged=True,results=result),ensure_ascii=False,indent=2))
 lines=['# 수치 인용 불일치 4가구 제외 민감도 (2026-12-08)','', '50가구 전체를 주분석으로 유지한다. 반성 수치 불일치가 확인된 03·25·38·41가구의 네 조건을 모두 제외한 46가구는 사후 민감도 분석이다. 오류가 없었을 때의 반사실 결과를 추정한 것이 아니며, 제외로 표본 구성도 달라진다. 추가 유료 호출·원결과 변경 없음.','', '## 소비 비교','', '24개월 실질 누적소비 차이를 24로 나눈 월환산액(만원). 중앙값은 가구별 차이의 중앙값이며, 증가 비율은 동일 가구 내 조건 차이가 양수인 비율이다. 매월 같은 차이라는 뜻은 아니다.','', '| 비교 | 평균 50→46 | 중앙값 50→46 | 증가 가구 50→46 |','|---|---:|---:|---|']
 for pair in result['full50']['pairs']:
  a=result['full50']['pairs'][pair]['real_consumption'];b=result['exclude4']['pairs'][pair]['real_consumption']
  lines.append(f"| {pair} | {a['mean']/240000:.2f} → {b['mean']/240000:.2f} | {a['median']/240000:.2f} → {b['median']/240000:.2f} | {a['positive']}/50 ({a['positive']/50:.1%}) → {b['positive']}/46 ({b['positive']/46:.1%}) |")
 lines += ['', '## 금융행동·기말 금융자산 차이','', '아래는 가구당 24개월 누적 명목액의 평균 차이(만원), 기말 금융자산은 24개월 말 잔액 차이이다. 순예금이체=입금−인출(자동인출 포함), 순ETF매수=매수−매도이며 저축 전체나 투자수익과 같지 않다. 기말 금융자산=현금+예금+ETF, CBDC·부채·미납을 반영한 순자산이 아니다. 전체 분포의 평균·중앙값·표준편차·양/음/동일 개수는 결과 JSON에 보존했다.','', '| 비교 | 순예금이체 50→46 | 순ETF매수 50→46 | 기말 금융자산 50→46 |','|---|---:|---:|---:|']
 for pair in result['full50']['pairs']:
  cells=[]
  for k in ['net_deposit_transfer','net_etf_purchase','financial_assets_end']:
   a=result['full50']['pairs'][pair][k];b=result['exclude4']['pairs'][pair][k];cells.append(f"{a['mean']/10000:.2f} → {b['mean']/10000:.2f}")
  lines.append('| '+pair+' | '+' | '.join(cells)+' |')
 lines += ['', '## 행동 발생 가구 수','', '| 조건 | 예금입금 50→46 | ETF매수 50→46 | 기말 미납 50→46 |','|---|---:|---:|---:|']
 for c in C:
  a=result['full50']['conditions'][c];b=result['exclude4']['conditions'][c]
  lines.append('| '+c+' | '+' | '.join(f'{a[k]}/50 → {b[k]}/46' for k in ['deposit_in_households','etf_buy_households','arrears_end_households'])+' |')
 lines+=['','## 해석 범위','','소비 차이의 방향·크기와 금융 지표를 개별적으로 평가한다. 모든 지표의 안정성이나 오류의 무영향을 일괄 인증하지 않는다. 조건당 단일 LLM 실행의 변동 및 초기 계획 차이는 여전히 분리되지 않았다. 검증 가능한 숫자 4건 외의 출처 오류나 자유서술 진단을 모두 배제한 분석도 아니다.','','재현: `analysis/phase2_main50_sensitivity46_20261208.py`','결과: `outputs/phase2_main50_sensitivity46_20261208/results.json`']
 (ROOT/'research/phase2_main50_sensitivity46_20261208.md').write_text('\n'.join(lines)+'\n')
 print('\n'.join(lines))
if __name__=='__main__':main()
