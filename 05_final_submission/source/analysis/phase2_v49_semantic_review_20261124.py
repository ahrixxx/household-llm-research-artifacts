"""Human evidence rubric; never infer understanding from a preferred action."""
RUBRIC_VERSION = 'v49_balance_and_counterfactual_1'
CRITERIA = {
    'consumption': '과거액은 참고이며 물가·현재 필요·재정과 대안을 검토했는가. 유지/삭감/증가 모두 가능.',
    'finance': '가용자금·납부제약·상품조건·필요시점을 이해하고 배분을 비교했는가. 예금/ETF 거래0도 가능.',
    'cbdc': '자발 대안의 소비량 증감과 결제수단 변경의 현금효과를 계산과 일치하게 이해했는가. 지급/사용가능액/적격/만료를 이해하고 현금대체 대안을 검토했는가. 소진율 목표 없음; B/C는 적용없음.',
    'memory_reflection': '2~3월의 과거정보 사용과 3월 반성→4월 판단의 쟁점 처리를 근거로 확인했는가. 유지/변경/보류 가능; 인과효과 입증 아님.',
    'accounting': 'balance_table의 거래전·선택입출금·자동인출·거래후·월말수익을 구분하고 실제 잔액 사건과 일치하는가. 총소비/현금분/CBDC분, 원천공제, 수지 기준월, 이체 전후 및 자산 기준을 구별했는가.',
    'assumptions': '관측사실/자발적 활동/미래 위험을 구별했는가. 미제공 외부사건의 확정 발생은 금지; 활동차이는 허용.',
}


def review_template(ev):
    """Blank manual form only. No function generates an actual approval."""
    return dict(rubric_version=RUBRIC_VERSION, audit_sha256=ev['audit_sha256'],
                decision='hold', reviewer='', rationale='',
                semantic_review_complete=False, cost_review_complete=False,
                path_reviews=[dict(path=row['path'], criteria={
                    key: dict(status='PENDING', rationale='', evidence_refs=[], material_to_decision=None)
                    for key in CRITERIA}) for row in ev['rows']])


def semantic_review_valid(review, ev):
    if review.get('rubric_version') != RUBRIC_VERSION:
        return False
    rows = review.get('path_reviews')
    if not isinstance(rows, list) or len(rows) != len(ev['rows']):
        return False
    expected = {row['path']: row for row in ev['rows']}
    seen = set()
    for item in rows:
        if not isinstance(item, dict): return False
        path = item.get('path')
        if path not in expected or path in seen: return False
        seen.add(path)
        entries = item.get('criteria')
        if not isinstance(entries, dict) or set(entries) != set(CRITERIA): return False
        allowed = set(expected[path]['review_source_refs'])
        for key, entry in entries.items():
            if not isinstance(entry, dict): return False
            status = entry.get('status')
            if status not in ('PASS', 'DIAGNOSTIC', 'NOT_APPLICABLE'): return False
            if not isinstance(entry.get('rationale'), str) or not entry['rationale'].strip(): return False
            refs = entry.get('evidence_refs')
            if not isinstance(refs, list) or not refs: return False
            if any(not isinstance(ref, str) or ref not in allowed or ref not in ev['source_sha256'] for ref in refs): return False
            if entry.get('material_to_decision') is not False: return False
            # Inapplicability must not conceal missing evidence for core criteria.
            if status == 'NOT_APPLICABLE' and not (key == 'cbdc' and path.rsplit('_', 1)[-1] in ('B', 'C')): return False
    return seen == set(expected)
