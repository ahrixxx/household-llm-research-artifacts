from pathlib import Path
import json,statistics,csv,collections
import phase2_main100_aggregate_20261130 as a
r=Path('outputs/phase2_main50_v53_live');o=r/'completion_analysis_20261205';s=json.loads((o/'summary.json').read_text());ps=json.loads((o/'paths_private.json').read_text());pairs=json.loads((o/'pairs_private.json').read_text());diag=json.loads((o/'diagnostics_private.json').read_text());ui=json.loads((o/'ui6to7_private.json').read_text());sens=json.loads((o/'sensitivity49_private.json').read_text())
labels={'B':'무지급','C':'현금','D0':'만료 없는 CBDC','D1':'만료 있는 CBDC'}
counts=collections.Counter();remaining=[]
for d in diag:
 horizon=bool(d['contract']) and all(v['expected'] is None for v in d['contract'].values())
 other=bool(d['environment'] or d['household_mismatch'] or d['cashflow'] or not d['choice_execution_match'] or d['action_claim_errors'])
 if horizon and not other:counts['horizon_only']+=1
 else:remaining.append(d)
 for k in ['environment','household_mismatch','cashflow','action_claim_errors']:counts[k]+=bool(d[k])
 counts['choice_execution_mismatch']+=not d['choice_execution_match']
 counts['contract_nonnull_expected']+=any(v['expected'] is not None for v in d['contract'].values())
(o/'diagnostic_classification.json').write_text(json.dumps({'counts':dict(counts),'other_rows':remaining},ensure_ascii=False,indent=2))
lines=['# 50가구 본실험 24개월 완료 분석 (2026-12-05)','', '50가구 × 4조건 × 24개월의 4,800집행과 4,800반성포함 주기가 모두 완료됐다. 200경로 모두 완주했으며 결측을 0으로 채우지 않았다. 추가 50가구는 실행하지 않았다.','', '## 1. 주요 결과','', '| 조건 | 월평균 소비(만원) | 24개월 누적 평균(만원) | 누적 중앙값(만원) | 누적 가구간 표준편차(만원) | 기말 금융자산 평균(만원) |','|---|---:|---:|---:|---:|---:|']
for c,z in s['condition_summary'].items():
 t=z['cumulative_consumption'];lines.append(f"| {labels[c]} | {z['monthly_mean_consumption']/1e4:.2f} | {t['mean']/1e4:.2f} | {t['median']/1e4:.2f} | {t['household_sd']/1e4:.2f} | {z['mean_financial_assets_end']/1e4:.2f} |")
lines+=['','금융자산은 현금+예금+ETF 평가액이며 CBDC 잔액은 제외한다. 미납을 차감한 순자산이나 총자산을 뜻하지 않는다. 표준편차는 가구 간 분산이며 LLM 반복실행 불확실성이 아니다.','', '## 2. 동일 가구의 6쌍 비교와 두 반응비율','', '| 비교(앞−뒤) | 24개월 소비차 평균(만원) | 중앙값(만원) | 표준편차(만원) | 증가/동일/감소 가구 | 지급액 대비 소비차: 총액비 / 가구별비 평균 |','|---|---:|---:|---:|---|---|']
for p in pairs:
 d=p['difference_statistics']['consumption'];m=p['mpc'];ratio=f"{m['aggregate_ratio']*100:.2f}% / {m['household_ratios']['mean']*100:.2f}%" if m else '해당 없음'
 lines.append(f"| {p['comparison']} | {d['mean']/1e4:.2f} | {d['median']/1e4:.2f} | {d['household_sd']/1e4:.2f} | {d['positive']}/{d['zero']}/{d['negative']} | {ratio} |")
lines+=['','두 비율은 (지급조건−무지급)의 소비차를 동일 기간 지급액으로 나눈 모의실험 반응비율이다. 실제 인간의 구조적 MPC 또는 정책 인과효과를 식별한 것이 아니다. C/D 간 비교는 지급액 차이가 없으므로 해당 분모로 MPC를 만들지 않는다.','', '## 3. 소비 유지·예금·ETF','', '| 조건 | 24개월 총소비 동일 가구 | 예금 입금 가구/개월 | ETF 매수 가구/개월 | ETF 매도 개월 | 기말 미납 가구 |','|---|---:|---:|---:|---:|---:|']
for c,z in s['condition_summary'].items():lines.append(f"| {labels[c]} | {z['constant_total_paths']}/50 | {z['deposit_in_paths']}/50 · {z['deposit_in_months']}/1200 | {z['etf_buy_paths']}/50 · {z['etf_buy_months']}/1200 | {z['etf_sell_months']} | {z['arrears_end_paths']}/50 |")
lines+=['','소비 불변은 관찰된 명목 금액의 동일함을 뜻한다. 합리적 유지인지 초기 계획 고착인지는 원문·대안 비교 감사를 추가로 해야 하며 이 표만으로 확정하지 않는다. 예금 미입금이 전반적인 현상이라는 해석은 맞지 않지만 ETF 매수는 매우 드물다. 투자하지 않은 선택의 타당성이나 시스템 기회 제약은 이 집계만으로 판정하지 않는다.','', '## 4. CBDC 사용·만료·유효 잔액','', '| 조건 | 지급액 대비 사용 | 만료 | 기말 유효잔액 |','|---|---:|---:|---:|']
for c in ['D0','D1']:
 z=s['condition_summary'][c];g=z['cbdc_grant'];lines.append(f"| {labels[c]} | {100*z['cbdc_used']/g:.2f}% | {100*z['cbdc_expired']/g:.2f}% | {100*z['cbdc_end']/g:.2f}% |")
lines+=['','지급=소비사용+만료+기말잔액 항등식을 200경로 모두 검증했다. 만료 없는 D0 잔액을 만료·낭비로 부르지 않는다. D1의 소비 증가가 모두 만료 회피 때문인지는 원문과 정책 외 초기 계획 변동을 구분해야 한다.','', '## 5. 금융행동과 현금 지출 대체','', '| 조건 | 가구당 예금입금 누계(만원) | 예금인출 누계 | ETF매수 누계 | 예금이자 누계 | 배당 누계 | ETF평가손익 누계 |','|---|---:|---:|---:|---:|---:|---:|']
for c in labels:
 ts=[a.totals(p['months']) for p in ps if p['condition']==c];means={k:statistics.mean(t[k] for t in ts)/1e4 for k in ['deposit_in','deposit_out','buy','interest','dividend','etf_price_gain']};lines.append('| '+labels[c]+' | '+' | '.join(f'{v:.2f}' for v in means.values())+' |')
lines+=['','입금·인출은 총거래 흐름이므로 예금 잔액 증가나 경제학적 저축과 동일시하지 않는다.','', '| C 대비 | 24개월 현금 소비차 평균(만원) | 기말 현금차 | 기말 예금차 | 기말 ETF차 | 기말 미납차 |','|---|---:|---:|---:|---:|---:|']
for p in pairs:
 if p['comparison'] in ['D0-C','D1-C']:
  d=p['difference_statistics'];lines.append('| '+p['comparison']+' | '+' | '.join(f"{d[k]['mean']/1e4:.2f}" for k in ['cash_consumption','cash_end','deposit_end','etf_end','arrears_end'])+' |')
lines+=['','이는 같은 가구 조건 간 관측 차이다. 절약된 현금 1원이 어느 목적에 갔는지를 인과적으로 추적한 분해는 아니다. 기타 현금지출·의무납부·이자·배당·ETF가격변화도 함께 작용한다.','', '## 6. 6→7개월 변화·물가·민감도','']
for c,d in ui.items():lines.append(f"- {labels[c]}: 6→7개월 월소비 평균 변화 {d['mean']/1e4:.2f}만원, 감소 {d['negative']}/50가구. 모든 가구가 같은 실업급여 종료 노출을 가졌다는 뜻은 아니다.")
lines+=['','2024년 금액은 고정 설계의 CPI 111.59/114.18로 2023년 가격에 환산했다. 명목액 불변은 실질 구매량 유지와 다르다.']
for p in pairs[:3]:lines.append(f"- {p['comparison']} 실질 총액 반응비율 {100*p['mpc']['real_aggregate_ratio']:.2f}% (명목 {100*p['mpc']['aggregate_ratio']:.2f}%).")
lines+=['','27가구의 네 조건을 모두 제외한 49가구 민감도에서 6쌍 평균 소비차의 부호는 모두 유지됐다.']
for p in sens[:3]:lines.append(f"- 49가구 {p['comparison']} 총액 반응비율 {100*p['mpc']['aggregate_ratio']:.2f}%.")
lines+=['', '## 7. 검증과 한계','',f"- 4,800개월의 상태·관측·선택·집행·장부를 공통 엔진으로 독립 재계산하여 일치 확인. 원자료/원응답 파일 해시 불변. 선택−집행 불일치 {counts['choice_execution_mismatch']}건.",f"- 설명 진단 {len(diag)}행 중 {counts['horizon_only']}행은 시뮬레이션 범위 밖 미래 지급값의 null 기준과 답변 차이만 나타남. 나머지 {len(remaining)}행을 별도로 보존했다. 범위 밖 응답을 곧바로 당월 집행 오류로 분류하지 않았다.",f"- 반성 숫자 자동대조 {s['reflection_claim_audit']['claims']:,}건 중 불일치 {s['reflection_claim_audit']['mismatches']}건. 설명의 완전 정확성 및 기억의 행동 인과효과를 인증하지 않는다.",f"- 요청/응답 원문과 형식 복구·명시승인 재시도 이력을 보존했다. 통신 결과불명 원예약은 유지되며 완주 결과의 결측을 의미하지 않는다.",f"- 독립 본실험 장부상 사용·예약 합계 {float(s['budget_including_reservations_cny']):.2f}위안 / 상한 2,500위안. 충전계정 잔액이나 실제 최종 청구액 조회가 아니다.",'- 50가구는 분포를 고려해 선정한 표본이며 인구 전체를 대표한다고 단정하지 않는다. 조건당 한 번의 LLM 실행으로 초기 계획의 우연성·모델 변동을 정책 차이와 완전히 분리하지 못한다. 실제 사람의 정답이나 행동 실증을 대체하지 않는다.','', '## 재현 산출물','', '- 실행: `PYTHONPATH=analysis:code .venv/bin/python analysis/phase2_main50_completion_analysis_20261205.py` (출력폴더가 이미 있으면 새 버전/경로 사용).','- 개인정보가 포함될 수 있는 가구별 경로·월별 값·6쌍·49가구 민감도·진단·원본 해시는 live/completion_analysis_20261205에 보존.','- 본 보고서는 집계값만 수록. 추가 유료호출·추가50가구 실행 없음.']
Path('research/phase2_main50_completion_analysis_20261205.md').write_text('\n'.join(lines)+'\n')
rows=[]
for p in ps:
 for m in p['months']:
  rows.append({**{k:v for k,v in m.items() if k!='consumption_items'},'household':p['household'],'condition':p['condition'],**{'item_'+k:v for k,v in m['consumption_items'].items()}})
with (o/'monthly_table_private.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print('diagnostic_counts',dict(counts),'other_rows',len(remaining));print('report_saved')
