"""Narrow lossless format adaptation; no action or factual truth correction."""
from .store import clone, digest

def normalize(stage, value, month, *, response_key=None, namespace=None, horizon_end=None):
    original = clone(value)
    if not isinstance(value, dict):
        return value, dict(adapter='v4', changed=False)
    value = clone(value)
    extras = {}
    for key, expected in [('type','json_object'), ('stage',stage), ('month',month), ('currency','KRW')]:
        if key in value:
            if value[key] != expected:
                raise ValueError('conflicting response metadata')
            extras[key] = value.pop(key)
    if stage in ('plan','revise_plan','reflect'):
        for key in ['household_understanding','environment_understanding','asset_payment_reason']:
            if key in value:
                extras[key] = value.pop(key)
    # Extra plan-only explanation is audited, never substituted into facts/actions.
    if stage in ('plan','revise_plan') and 'contract_understanding' in value:
        if not isinstance(value['contract_understanding'], dict):
            raise ValueError('extra contract explanation must be an object')
        extras['contract_understanding'] = value.pop('contract_understanding')
    if stage in ('plan','revise_plan') and 'explanation' in value:
        if not isinstance(value['explanation'],dict):raise ValueError('plan explanation must be object')
        extras['explanation'] = value.pop('explanation')
    if stage == "decide" and month > 1 and isinstance(value.get("household_understanding"), dict):
        extras["household_understanding_after_first_month"] = value["household_understanding"]
        value["household_understanding"] = None
    if stage == 'plan':
        expected_metadata = dict(id='plan/'+response_key if response_key else None,
                                 namespace=namespace, plan_start_month=month,
                                 plan_horizon_end=horizon_end)
        for key, expected in expected_metadata.items():
            if key in value:
                if expected is None or value[key] != expected:
                    raise ValueError('conflicting plan envelope metadata')
                extras[key] = value.pop(key)
    # Choice-only diagnostic attached to a plan: preserve, never use as plan truth.
    if stage in ('plan', 'revise_plan') and 'cashflow_check' in value:
        diagnostic = value['cashflow_check']
        fields = {'reference_month','net_cash_income_krw','current_cash_outflow_krw','balance_before_saving_krw'}
        if not isinstance(diagnostic,dict) or set(diagnostic)!=fields:
            raise ValueError('invalid extra plan cashflow fields')
        if any(type(v)is not int for v in diagnostic.values()) or not 1<=diagnostic['reference_month']<=24 or diagnostic['current_cash_outflow_krw']<0:
            raise ValueError('invalid extra plan cashflow types')
        extras['cashflow_check_not_plan_fact'] = value.pop('cashflow_check')
    if stage == 'decide' and isinstance(value.get('explanation'), dict):
        for key in ('text_note', 'deviation_reason'):
            if key in value['explanation']:
                if value['explanation'][key] is not None:
                    raise ValueError('nonempty extra explanation requires review')
                extras['explanation.'+key] = value['explanation'].pop(key)
        if 'basis' in value['explanation']:
            basis = value['explanation']['basis']
            if not isinstance(basis, str) or not basis.strip():
                raise ValueError('invalid explanatory basis')
            extras['explanation.basis'] = value['explanation'].pop('basis')
    schedule_explanations = {}
    if stage in ('plan','revise_plan') and isinstance(value.get('schedule'),dict):
        for target_month, entry in value['schedule'].items():
            if isinstance(entry,dict):
                separated = {}
                for key in ['asset_payment_reason','environment_understanding','household_understanding']:
                    if key in entry:
                        if key == 'asset_payment_reason' and not isinstance(entry[key],str):
                            raise ValueError('schedule explanation must be text')
                        separated[key] = entry.pop(key)
                if separated:
                    schedule_explanations[target_month] = separated
    action_claim_sources = []
    if stage == 'decide' and isinstance(value.get('action_claims'),list):
        for index, claim in enumerate(value['action_claims']):
            if isinstance(claim,dict) and 'source_id' in claim:
                if not isinstance(claim['source_id'],str) or not claim['source_id'].strip():
                    raise ValueError('claim source must be nonempty text')
                action_claim_sources.append(dict(index=index,source_id=claim.pop('source_id')))
    arrears = None
    if stage == 'decide' and isinstance(value.get('environment_understanding'),dict):
        raw = value['environment_understanding'].get('arrears_open_krw')
        if isinstance(raw,dict):
            if any(type(v) is not int or v<0 for v in raw.values()):
                raise ValueError('invalid arrears breakdown')
            arrears = clone(raw)
            if set(raw) == {'debt','health','pension'}:
                rent = value['environment_understanding'].get('rent_arrears_open_krw')
                if type(rent) is not int or rent < 0:
                    raise ValueError('invalid arrears breakdown')
                arrears['rent'] = rent
            elif set(raw) != {'debt','health','pension','rent'}:
                raise ValueError('invalid arrears breakdown')
            value['environment_understanding']['arrears_open_krw'] = sum(arrears.values())
    if 'action' in original:
        assert original['action'] == value['action']
    if 'schedule' in original:
        expected = clone(original['schedule'])
        for m in schedule_explanations:
            for key in schedule_explanations[m]:
                expected[m].pop(key)
        assert expected == value['schedule']
    return value, dict(adapter='v4', original_parsed_sha256=digest(original),
                       normalized_sha256=digest(value), separated_extra_fields=extras,
                       reported_arrears_breakdown=arrears, separated_schedule_explanations=schedule_explanations, separated_action_claim_sources=action_claim_sources,
                       interpretation='Only respondent breakdown summed; no substitution of true amounts',
                       action_and_schedule_unchanged=True)
