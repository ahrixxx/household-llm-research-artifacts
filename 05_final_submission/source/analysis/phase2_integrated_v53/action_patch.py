"""Transport-only decision patches; complete requested actions remain ledger truth.

No provider, clipping, rebalancing, or change to mandatory payment rules.
"""
from copy import deepcopy
from .contracts import action, exact, ITEMS
from .store import digest

PATCH_PATHS = frozenset(
    ['/consumption_krw/'+k for k in ITEMS if k != 'housing']
    + ['/cbdc_use_krw/'+k for k in ITEMS]
    + ['/other_cash_spending_krw/'+k for k in ('gifts','donations','allowance')]
    + ['/housing_payment_krw/other_housing', '/buy_units', '/sell_units', '/deposit_delta_krw'])

INSTRUCTION = '''
최종 선택에서는 전체 action을 다시 쓰지 않고 action_selection으로 답한다.
context.action_baseline은 현재 계획의 이번 달 행동표다. baseline_sha256과 month를 그대로 참조한다.
mode는 keep 또는 patch다. keep이면 changes는 빈 목록, patch이면 변경할 항목을 changes의 {path,value} 목록으로 모두 지정한다.
value는 변경 후 절대값이다. 누락한 항목은 유지하고 명시한 0은 0으로 바꾼다. 예금 거래액 양수는 입금, 음수는 인출이며 증감 연산이 아니다.
allowed_paths의 항목만 바꿀 수 있다. 주거비 합계는 월세와 기타 주거비에서 시스템이 합산한다. 월세·과거 월세 미납은 기존 공통 의무납부 규칙으로 처리한다.
소비와 CBDC 결제액은 별개 선택이다. 필요한 연관 변경을 함께 지정한다. 시스템이 예금·소비·투자·결제액을 알아서 재배분하지 않는다.
action_claims는 변경 목록이 아닌 완성될 요청 행동표에 대한 자신의 설명이다. 기준 유지와 변경 모두 자유이며 유지가 자동 기본값은 아니다.
'''

def baseline(request):
    plan = request['context']['active_plan']
    month = request['month']
    value = deepcopy(plan['data']['schedule'][str(month)])
    action(value)
    return dict(plan_id=plan['id'], month=month, action=value,
                baseline_sha256=digest(dict(plan_id=plan['id'], month=month, action=value)))

def prepare_request(request):
    if request['stage'] != 'decide':
        return request
    r = deepcopy(request)
    b = baseline(r)
    r['context']['action_baseline'] = dict(
        plan_id=b['plan_id'], month=b['month'], baseline_sha256=b['baseline_sha256'],
        action_source='context.active_plan.data.schedule.'+str(b['month']),
        allowed_paths=sorted(PATCH_PATHS))
    r['output_contract'].pop('action')
    r['output_contract']['action_selection'] = dict(
        mode='keep | patch', month=b['month'], baseline_sha256=b['baseline_sha256'],
        changes=[])
    r['system'] += INSTRUCTION
    return r

def materialize(selection, b):
    exact(selection, {'mode','month','baseline_sha256','changes'})
    if type(selection['month']) is not int or selection['month'] != b['month']:
        raise ValueError('wrong baseline month')
    if selection['baseline_sha256'] != b['baseline_sha256']:
        raise ValueError('stale baseline hash')
    changes = selection['changes']
    if not isinstance(changes,list):
        raise ValueError('changes must be a list')
    if selection['mode'] not in ('keep','patch'):
        raise ValueError('unknown selection mode')
    if (selection['mode']=='keep' and changes) or (selection['mode']=='patch' and not changes):
        raise ValueError('mode and changes disagree')
    result = deepcopy(b['action']); seen=set()
    for entry in changes:
        exact(entry, {'path','value'})
        path, value = entry['path'], entry['value']
        if not isinstance(path,str) or path not in PATCH_PATHS or path in seen:
            raise ValueError('forbidden or duplicate patch path')
        seen.add(path)
        if type(value) is not int or (path != '/deposit_delta_krw' and value < 0):
            raise ValueError('absolute integer action required')
        parts = path[1:].split('/')
        target = result
        for part in parts[:-1]: target=target[part]
        target[parts[-1]]=value
    result['consumption_krw']['housing'] = (
        result['housing_payment_krw']['current_rent'] + result['housing_payment_krw']['other_housing'])
    action(result)
    # Economic feasibility, including CBDC coupling, remains the existing preview's
    # responsibility. Do not relabel an infeasible choice as a syntax error.
    return result

def materialize_response(parsed, request):
    if 'action' in parsed or 'action_selection' not in parsed:
        raise ValueError('compact decision required; mixed full action forbidden')
    b=baseline(request)
    if parsed.get('plan_id') != b['plan_id']:
        raise ValueError('decision references another plan')
    result=deepcopy(parsed)
    selection=result.pop('action_selection')
    result['action']=materialize(selection,b)
    audit=dict(baseline=b, selection=deepcopy(selection), requested_action=deepcopy(result['action']),
               requested_action_sha256=digest(result['action']), arithmetic_origin='system_materialization',
               llm_understanding_certified=False, automatic_rebalancing=False)
    return result,audit

def encode_action(target, b):
    """Offline test/conversion helper only; never used to choose a live action."""
    action(target)
    changes=[]
    for path in sorted(PATCH_PATHS):
        old,new=b['action'],target
        for part in path[1:].split('/'): old,new=old[part],new[part]
        if old != new: changes.append(dict(path=path,value=new))
    selection=dict(mode='patch' if changes else 'keep',month=b['month'],
                   baseline_sha256=b['baseline_sha256'],changes=changes)
    if materialize(selection,b) != target:
        raise ValueError('target changes system-controlled fields')
    return selection
