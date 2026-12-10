# 중간보고 이후 연구 코드 안내

최종보고서의 연구 과정·산출물 증빙에서 실제 구현을 찾아보기 위한 지도다. 아래 링크는 소스코드이며 가구별 데이터나 출력 파일이 아니다.

| 연구 작업 | 소스 진입점 | 구분 |
|---|---|---|
| 1-A 본실험 및 3회 반복 평가 | [평가](05_final_submission/source/code/phase1_inputs/analyze_phase1a_final_three_20261026.py), [관련 소스](05_final_submission/source/code/phase1_inputs) | 관측 소비 재현 |
| 1-B 기본형·혼합형 평가 | [기본형](05_final_submission/source/code/phase1_inputs/analyze_b839_basic_20261028.py), [혼합형](05_final_submission/source/code/phase1_inputs/analyze_b839_hybrid_20261028.py) | 공통 표본별 비교 |
| 공급자 비교·반복 안정성 | [공급자 비교](05_final_submission/source/code/phase1_inputs/analyze_terra_b839_20261030.py), [반복](05_final_submission/source/code/phase1_inputs/analyze_terra_repeat200_20261030.py) | 1차 후속 평가 |
| 표본·실험 입력 | [50가구 선정](05_final_submission/source/analysis/phase2_main50_sample_20261130.py), [입력 연결](05_final_submission/source/analysis/phase2_main50_inputs_20261130.py) | 개인 입력파일 제외 |
| 계획·선택·기억·반성 | [엔진](05_final_submission/source/analysis/phase2_integrated_v53/engine.py), [기억](05_final_submission/source/analysis/phase2_integrated_v53/memory.py), [프롬프트](05_final_submission/source/analysis/phase2_integrated_v53/prompts.py) | 이전 모듈 import도 함께 제공 |
| 지급·납부·예금·ETF 장부 | [장부](05_final_submission/source/analysis/phase2_integrated_v53/ledger.py), [납부](05_final_submission/source/analysis/phase2_integrated_v53/mandatory_payment.py), [ETF 정보 연결](05_final_submission/source/analysis/phase2_etf_bridge_20261119.py) | LLM 선택과 시스템 정산 분리 |
| 실행·병렬·검토 관문 | [실행기](05_final_submission/source/analysis/phase2_main50_execution_v2_20261130.py), [런처](05_final_submission/source/analysis/phase2_main50_launch_v3_20261130.py), [경로별 격리](05_final_submission/source/analysis/phase2_main50_isolated_launch_20261202.py) | 기존 승인·해시 검증 필요 |
| 과금·호출·복구 | [예산](05_final_submission/source/analysis/phase2_main50_budget_cny_20261130.py), [마지막 승인 복구](05_final_submission/source/analysis/phase2_main50_approved_retry2final_20261205.py) | 운영 이력, 자동 재실행 금지 |
| 완료·소비·금융·시간 경로 | [완료 분석](05_final_submission/source/analysis/phase2_main50_completion_analysis_20261205.py), [시간·실증 대조](05_final_submission/source/analysis/phase2_main50_time_empirical_20261208.py), [집계기](05_final_submission/source/analysis/phase2_main100_aggregate_20261130.py) | 기존 결과 재집계용 |
| CBDC 고정소비 결제 재배정 | [분석·검증](05_final_submission/source/analysis/phase2_main50_fixed_consumption_cbdc_20261210.py) | 추가 유료 호출 없는 장부 대조 |
| KDI 지표 연결·탐색 | [연결](05_final_submission/source/analysis/phase2_main50_kdi_linkage_20261210.py), [결과](05_final_submission/source/analysis/phase2_main50_kdi_outcomes_20261210.py), [확인](05_final_submission/source/analysis/phase2_kdi_final_checks_20261210.py) | 원지표·가구 매핑 제외 |
| 검증 코드 | [수치 일치](05_final_submission/source/analysis/phase2_main50_final_consistency_20261208.py), [기억 검사](05_final_submission/source/analysis/test_phase2_v53_full_memory_20261130.py), [집계 검사](05_final_submission/source/analysis/test_phase2_main100_aggregate_20261130.py) | 일부 검사는 비공개 입력 필요 |
| 비교모형 개발 이력 | [590가구 실행기](05_final_submission/source/analysis/phase2_benchmark590_runner_20261119.py), [ETF 모형](05_final_submission/source/analysis/phase2_etf_dp_one_20261119.py) | 최종 결과의 타당성 검증으로 채택하지 않음 |

초기 소스의 실행 횟수·금액·승인 문구는 해당 시점의 기록이다. 최종 분석의 범위와 해석은 [최종 보고서](05_final_submission/reports/scenario_comparison_report.pdf)를 따른다. 추가 50가구와 취소된 비교실험 준비 코드를 완료된 실험으로 표현하지 않는다.

[파일별 의존성](05_final_submission/SOURCE_DEPENDENCIES.json) · [재현에 필요한 비공개 자료와 제한](05_final_submission/source/README.md)
