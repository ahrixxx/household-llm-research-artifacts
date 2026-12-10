# 최종 제출 산출물

2026년 12월 10일 정리. 최종보고서의 산출물·증빙에 연결하는 자료다. 기존 01~04 폴더는 10월 개발 과정 자료로 보존하고 최종 결과는 이 폴더에서 구분한다.

| 산출물 | 최종 증빙 | 권장 화면 |
|---|---|---|
| 가구자료 구축 코드·변수 명세 | [변수·표본·실행환경](reports/phase2_main50_data_runtime_appendix_20261208.md), [선정 코드](source/analysis/phase2_main50_sample_20261130.py), 기존 01 폴더의 1차 구축 코드 | 변수 매핑 표와 표본 구성 설명 |
| 1차 소비 재현 실험·평가 | [1-A 최종 3회 분석](reports/phase1a_final_three_analysis_2026_10_26.md), [1-B 기본·혼합 비교](reports/phase1b_hybrid_analysis_20261028.md), [공급자 공통표본 비교](reports/terra_b839_analysis_20261030.md), [반복 안정성](reports/terra_repeat200_analysis_20261030.md) | 분석 표본·단위가 포함된 성능표와 보조지표 |
| 월별 시뮬레이션·검증 코드 | [최종 코어·연결 모듈](source/analysis/phase2_integrated_v53), [경제환경 명세](reports/phase2_main50_economic_environment_appendix_20261208.md), [수치 대조 기록](reports/phase2_main50_final_consistency_20261208.md) | 계획·집행·반성 연결 코드와 검증 범위·판정 |
| 시나리오 비교분석 보고서 | [제출용 PDF](reports/scenario_comparison_report.pdf), [통합 본문](reports/phase2_main50_scenario_report_integrated_20261210.md), [그림](figures) | PDF 표지와 조건별 결과표·시간 경로 그림 |
| 정책적 시사점 보고서 | [제출용 PDF](reports/policy_implications_report.pdf) | 소비·금융자산 차이, 가구별 반응 및 지급금 사용률과 성과의 구분에 관한 세 가지 결론 |
| 연구 설계·개선 과정 | 기존 [실험 개선 기록](../02_experiments/RESULT_LINKS.md)과 위 최종 검증 기록 | 개선 시도 및 결과의 변화가 드러나는 기록 |

1차 결과를 별도의 신규 독립보고서로 만들지 않고 기존 평가 결과·코드를 증빙으로 제공한다. 보고서 PDF에는 참고문헌과 목차·페이지 번호가 포함되어 있다. 통합 Markdown은 내용 열람용이며 PDF와 편집·각주 형식이 다르다.

## 해석과 공개 범위

1차는 관측된 소득·가구 상태에 조건부인 소비 재현 평가다. 비교표마다 공통 표본 수가 다르므로 서로 다른 표의 숫자를 같은 표본 결과로 비교하지 않는다. `terra`는 당시 실행 식별자이며 해당 공급자 비교 결과의 원래 표기를 보존했다.

2차는 선정된 50가구의 4조건·24개월 단회 시뮬레이션이다. 4,800경로월 완료와 장부 대조는 설명의 완전한 정확성이나 실제 인간의 정책효과를 인증하지 않는다. 과거 안전자산 비교모형은 최종 결과의 검증 기준으로 채택하지 않았다.

KLIPS 원자료·가구별 입력·식별자 매핑·원응답·실행 저널·API 키·학습 모델과 KDI 제공 원파일은 제외했다. 도표는 공개 보고서의 분포·집계 그림이며 가구 식별자나 원자료 테이블을 포함하지 않는다. [전체 소스 지도](../CODE_MAP.md) · [코드 재현 범위](source/README.md)와 [공개 정책](../DATA_POLICY.md)을 참고한다.

[출처·파일 해시](SOURCE_MANIFEST.json) · [이번 공개 패키지 점검](PUBLICATION_CHECK.md)
