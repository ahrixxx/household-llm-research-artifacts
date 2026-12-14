# LLM의 가구 소비 재현과 기본소득 지급방식별 시뮬레이션

한국노동패널에 근거한 가구자료로 LLM의 소비 재현 성능을 평가하고, 주요 소득원 실직이 지속되는 상황에서 기본소득의 지급방식별 소비·금융 행동을 비교한 연구다. 1차의 관측자료 평가를 바탕으로 2차 시나리오의 결과와 해석 한계를 구분하였다.

## 최종 제출 자료

[⑥ UBI Lab · 웹 대시보드 바로 열기](https://ahrixxx.github.io/household-llm-research-artifacts/) · [오프라인 HTML](dashboard/index.html) · [시나리오 비교분석 보고서](05_final_submission/reports/scenario_comparison_report.pdf)

연구 저장소와 동일한 대시보드 원본입니다. index.html을 다운로드해 브라우저에서 여세요. 내부의 연구 저장소 링크는 접근 권한이 필요할 수 있습니다. 보고서는 위 PDF 링크에서 열 수 있습니다. 화면 조회와 두 테스트는 원본 실험 출력 없이 가능합니다.

[50가구 연구자료 및 변수 설명](05_final_submission/households/) · 가구 재정 여건, 실험 입력, 월별 집행, 판단 기록과 진단

**[최종 산출물·파일 목록](05_final_submission/README.md)** · **[시나리오 비교분석 보고서 PDF](05_final_submission/reports/scenario_comparison_report.pdf)** · **[산출물 증빙 안내](EVIDENCE_INDEX.md)**

- 1차: 일반 가구와 퇴직 관련 가구의 소비 재현, 통계·기계학습 기준모형 및 혼합형 비교, 공급자 비교와 반복 안정성 분석.
- 2차: 동일 50가구에 무지급·현금·비만료형 CBDC·만료형 CBDC를 적용한 24개월 결과. 소비·지급분 사용·금융 행동과 자산 경로를 구분해 분석했다.
- [기능별 소스코드](CODE_MAP.md), 원자료 변수 명세, 경제환경, 집계 결과와 수치 검증 범위를 함께 제공한다.

## 개발 과정 보존

[01 자료 구축](01_data_pipeline/README.md) · [02 실험 개선](02_experiments/README.md) · [03 개발 결과](03_results/README.md) · [04 초기 시뮬레이션](04_policy_simulation/README.md)

위 01~04의 개발 수치와 정책 설정은 2026년 10월 기록이며 최종 본실험 결과로 읽지 않는다. [당시 안내와 합성 예제 실행 방법](README_DEVELOPMENT_20261022.md)을 보존했다. 기존 합성 예제는 최종 LLM 실험과 다르다.

## 이용·재현 범위

[공개 정책](DATA_POLICY.md) · [연구 소스의 의존성·한계](05_final_submission/source/README.md) · [최종 공개 점검](05_final_submission/PUBLICATION_CHECK.md)

대시보드에는 실험용 번호별 모의실험 결과와 LLM 판단 기록을 수록했다. 원자료와 전체 요청·응답 로그는 제외했다. 공개 소스만으로 최종 실험 전체를 독립 재실행할 수는 없다. 별도 오픈소스 라이선스는 부여하지 않았으며 외부 자료의 권리는 원저작자와 제공기관에 있다.
