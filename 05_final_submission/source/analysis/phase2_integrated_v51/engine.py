"""Monthly cognition loop with durable first choices and same-state correction.

Model.generate(stage, request) returns raw JSON text; model.identity is frozen.
The engine has no provider credentials/client and cannot launch a paid run itself.
"""
from dataclasses import asdict, dataclass
import json
from pathlib import Path

from .checks import check_claims, check_decision, check_understanding, compare_plan, environment_truth, check_full_understanding
from .contracts import COMMON_PROMPT, STAGE_PROMPTS, integer, output_contract, validate
from .ledger import validate_state
from .format_adapter import normalize
from .response_format import decode_response
from .memory import month_episode, previous_plan, recall
from .store import RecordStore, clone, digest


class UnknownCallOutcome(RuntimeError):
    """Request exists without a response. Never redispatch automatically."""


class InvalidModelOutput(RuntimeError):
    pass


@dataclass(frozen=True)
class EngineConfig:
    # Explicit run choices, not final experiment parameters or fitted thresholds.
    months: int
    plan_horizon_months: int
    recall_window_months: int
    recall_limit: int
    max_reselections: int
    remember_constraint_errors: bool

    def __post_init__(self):
        for field in ('months', 'plan_horizon_months', 'recall_window_months', 'recall_limit'):
            integer(getattr(self, field), 1)
        integer(self.max_reselections)
        if type(self.remember_constraint_errors) is not bool:
            raise ValueError('explicit error-memory policy required')
        if self.remember_constraint_errors:
            raise ValueError('correction history is excluded from economic memory')
        if self.recall_window_months < self.months:
            raise ValueError('recall must cover all available past months')

    @classmethod
    def study(cls, months=24):
        """Adopted cognition settings only, not payment rules or live approval."""
        return cls(months, 3, months, 5, 2, False)


class MonthlyEngine:
    def __init__(self, root, namespace, profile, initial_state, config, environment, model):
        validate_state(initial_state)
        self.store = RecordStore(root, namespace)
        self.config, self.environment, self.model = config, environment, model
        # Freeze implementation as well as all runtime rules and provider settings.
        implementation = {p.name: p.read_text() for p in sorted(Path(__file__).parent.glob('*.py'))}
        from phase2_v36_asset_basis_20261120 import __file__ as explanation_file
        from phase2_v34_net_income_20261120 import __file__ as net_file
        implementation['external_explanation'] = Path(explanation_file).read_text()
        implementation['external_net_income'] = Path(net_file).read_text()
        from phase2_integrated_v43 import prompts as prior_prompts
        implementation['inherited_v43_prompts'] = Path(prior_prompts.__file__).read_text()
        manifest = dict(engine='phase2_integrated_v51_compact_memory', implementation_hash=digest(implementation),
                        config=asdict(config), environment=environment.contract(),
                        model=clone(model.identity), reflection_schedule='simulation_month_3_6_9_etc_after_execution',
                        failure_disposition='schema1_reanswer_per_stage;economic2_reselections;unknown_no_retry;no_value_clipping',schema_reanswer_limit=1)
        with self.store.lock():
            self.store.put('config', 'run', 0, manifest)
            self.store.put('profile', 'fixed', 0, profile)
            self.store.put('state', 'initial', 0, initial_state)

    def _call(self, stage, key, month, payload):
        if self.store.get('response',key+'_schema_retry1') is not None:
            origin=key+'_schema_retry1'
            retry=clone(payload)
            retry['format_feedback']=self.store.get('request',origin)['data']['context']['format_feedback']
            parsed=self._call_once(stage,origin,month,retry)
            self.store.put('audit',key+'_response_origin',month,{'final_response_id':'response/'+origin,'schema_reanswered':True})
            return parsed
        try:
            parsed=self._call_once(stage,key,month,payload)
            origin=key
        except InvalidModelOutput:
            origin=key+'_schema_retry1'
            retry=clone(payload)
            retry['format_feedback']={'original_response_id':'response/'+key,'raw_response':self.store.get('response',key)['data']['raw_text'],'instruction':'앞선 응답이 JSON/필수 형식을 충족하지 못했다. 동일 정보·상태에서 계약에 맞는 새 응답을 제출한다. 원응답은 집행되지 않았고 보존된다. 금액을 임의로 복원한 것으로 취급하지 않는다.'}
            parsed=self._call_once(stage,origin,month,retry)
        self.store.put('audit',key+'_response_origin',month,{'final_response_id':'response/'+origin,'schema_reanswered':origin!=key})
        return parsed

    def _call_once(self, stage, key, month, payload):
        horizon_end = min(self.config.months, month + self.config.plan_horizon_months - 1)
        request = dict(stage=stage, month=month, system=COMMON_PROMPT + STAGE_PROMPTS[stage],
                       output_contract=output_contract(stage, month, horizon_end),
                       context=clone(payload))
        from .prompting import prepare_request
        request = prepare_request(request, self.environment)
        existing = self.store.get('request', key)
        saved = self.store.get('response', key)
        if existing and existing['data'] != request:
            raise ValueError('resume request changed')
        if saved and not existing:
            raise ValueError('orphan model response')
        if saved is None:
            if existing:
                raise UnknownCallOutcome(f'{key}: pending/unknown outcome; inspect journal, no replay')
            self.store.put('request', key, month, request)
            try:
                raw = self.model.generate(stage, clone(request))
            except Exception as exc:
                self.store.put('failure', key, month,
                               {'status': 'MODEL_OUTCOME_UNKNOWN', 'exception_type': type(exc).__name__})
                raise UnknownCallOutcome(f'{key}: provider failed; no automatic retry') from exc
            if not isinstance(raw, str):
                self.store.put('failure', key, month, {'status': 'PROVIDER_CONTRACT_ERROR'})
                raise UnknownCallOutcome('provider must return raw text; request will not be replayed')
            saved = self.store.put('response', key, month, {'raw_text': raw})
        from .compact_input import expand_request
        request = expand_request(request)
        try:
            parsed, syntax_audit = decode_response(saved['data']['raw_text'], stage, month)
            self.store.put('audit',key+'_syntax_v37',month,syntax_audit)
            if stage == 'decide':
                from .action_patch import materialize_response
                parsed, patch_audit = materialize_response(parsed, request)
                self.store.put('audit', key+'_action_patch', month, patch_audit)
            parsed, adaptation = normalize(stage, parsed, month, response_key=key.removesuffix("_schema_retry1"), namespace=self.store.namespace, horizon_end=horizon_end)
            self.store.put('audit',key+'_format_adapter_v37',month,adaptation)
            validate(stage, parsed, month, horizon_end)
        except (ValueError, TypeError, KeyError) as exc:
            self.store.put('failure', key + '_schema', month, {'status': 'INVALID_MODEL_SCHEMA'})
            raise InvalidModelOutput(f'{key}: invalid output; raw preserved, path stopped') from exc
        from .citations import review_answer
        self.store.put('audit',key+'_citation_v42',month,review_answer(parsed,request))
        from .explanation import explanation_review
        self.store.put('audit', key + '_explanation_review_v39', month, explanation_review(parsed, request))
        return parsed

    def _memory(self, month, observed):
        return recall(self.store, month, observed, self.config.recall_limit)

    def _prior_plan(self, month):
        return previous_plan(self.store, month)

    def _save_plan(self, stage, key, month, payload, previous):
        plan = self._call(stage, key, month, payload)
        record = self.store.put('plan', key, month, plan)
        self.store.put('audit', key, month,
                       dict(factual_memory=check_claims(plan['claims'], payload['sources']),
                            plan_revision=compare_plan(plan, previous, month)))
        return record

    def step(self, observed):
        """One month's *already available* information only, never an entire future path."""
        month = observed['month']
        integer(month, 1)
        if month > self.config.months:
            raise ValueError('outside configured horizon')
        with self.store.lock():
            return self._step_locked(month, clone(observed))

    def _step_locked(self, month, observed):
        key = f'm{month:03d}'
        if month > 1 and self.store.get('event', f'm{month-1:03d}_complete') is None:
            raise ValueError('previous month is not complete; no time advance')
        previous = self.store.get('state', 'initial' if month == 1 else f'm{month-1:03d}_close')
        opened = self.environment.open_month(previous['data'], month, observed)
        environment_truth(observed)  # Reject contradictory public facts before generation.
        self.store.put('event', key + '_ledger_environment', month, dict(observed=observed))
        public_observed = self.environment.public_observation(observed)
        environment_record = self.store.put('event', key + '_environment', month,
                                            dict(type='economic_environment', observed=public_observed,
                                                 tags=[t for e in observed['events'] for t in e['tags']]))
        opening = self.store.put('state', key + '_open', month, opened)
        complete = self.store.get('event', key + '_complete')
        if complete:
            return clone(complete['data'])
        structural = self.environment.structural_status(opened, observed)
        if structural['impossible']:
            result=dict(status='STRUCTURAL_PAYMENT_INABILITY',month=month,executed=False,
                        month_advanced=False,calculation=structural)
            self.store.put('failure',key+'_structural',month,result)
            return result
        memories, recall_audit = self._memory(month, observed)
        self.store.put('recall', key, month, recall_audit)
        sources = [self.store.get('profile', 'fixed'), opening, environment_record] + memories
        # Deduplicate while retaining deterministic ordering.
        sources = list({r['id']: r for r in sources}.values())
        prior_plan = self._prior_plan(month)
        payload = dict(sources=sources, previous_plan=prior_plan,
                       environment_contract=self.environment.contract(),
                       plan_horizon_end=min(self.config.months, month + self.config.plan_horizon_months - 1))
        plan = self._save_plan('plan', key + '_p000', month, payload, prior_plan)
        first_valid = None
        for attempt in range(self.config.max_reselections + 1):
            attempt_key = f'{key}_a{attempt:03d}'
            from .alternatives import compare
            comparison = compare(self.environment, opened, public_observed, plan['data']['schedule'][str(month)], plan['data']['alternative_action'])
            comparison_record = self.store.put('event', attempt_key + '_alternative_comparison', month,
                dict(type='plan_alternative_comparison', plan_id=plan['id'], **comparison))
            decision_payload = dict(payload, active_plan=plan, sources=payload['sources'] + [comparison_record])
            decision = self._call('decide', attempt_key, month, decision_payload)
            choice_record = self.store.put('choice', attempt_key, month, decision)
            preview = self.environment.preview(opened, observed, decision['action'])
            from .narrative import review_decision
            self.store.put('audit', attempt_key + '_narrative_v42', month, review_decision(decision, preview, month))
            audit = check_decision(decision, plan, payload['sources'], month)
            self.store.put('audit', attempt_key, month,
                           dict(consistency=audit, feasibility=preview,
                                cashflow_arithmetic=self.environment.assess_cashflow(decision, observed, preview),
                                environment_understanding=check_full_understanding(decision,decision_payload)))
            if attempt == 0:
                first_valid = preview['valid']
            if preview['valid']:
                execution = self.store.put('execution', key, month,
                                           dict(choice_id=choice_record['id'], plan_id=plan['id'], **preview))
                self.store.put('state', key + '_close', month, preview['closing_state'])
                from .balances import balance_table
                self.store.put('event', key + '_verified_balances', month, dict(type='verified_transaction_balances', execution_id=execution['id'], **balance_table(opened,preview,realized=True)))
                execution_audit = check_decision(decision, plan, payload['sources'], month, preview['action'])
                execution_audit['choice_equals_requested_record'] = decision['action'] == preview['requested_action']
                execution_audit['system_payment_adjustment'] = clone(preview['mandatory_payment'])
                execution_audit['difference_interpretation'] = 'System-mandated rent/payment financing; retain actual choice/execution differences, not an LLM explanation error by itself'
                self.store.put('audit', key + '_execution', month, execution_audit)
                from phase2_v33_diagnostics_20261120 import audit_execution
                previous_price = self.environment.market['monthly'][month-2]['close_price_krw'] if month>1 else self.environment.market['monthly'][0]['trade_price_krw']
                self.store.put('audit', key + '_financial_mechanism', month, audit_execution(self.environment, previous['data'], opened, observed, preview, previous_price))
                from phase2_v36_asset_basis_20261120 import comparison
                self.store.put('event', key + '_asset_comparison', month, comparison(month, previous['data'], opened, preview, previous_price, observed['etf_price_krw']))
                break
            feedback = self.store.put('event', attempt_key + '_feedback', month,
                                       dict(type='constraint_feedback', choice_id=choice_record['id'],
                                            violations=preview['violations'], calculation=preview['calculation'],
                                            unchanged_opening_state_id=opening['id'],
                                            unchanged_opening_state_hash=opening['data_hash'],
                                            executed=False, tags=['constraint_feedback']))
            if attempt == self.config.max_reselections:
                result = dict(status='BLOCKED_FEASIBILITY', month=month,
                              first_choice_feasible=first_valid, attempts=attempt + 1,
                              executed=False, month_advanced=False)
                self.store.put('failure', key + '_exhausted', month, result)
                return result
            payload = dict(payload, previous_plan=plan, feedback=feedback,
                           sources=payload['sources'] + [feedback])
            plan = self._save_plan('revise_plan', f'{key}_p{attempt+1:03d}', month, payload, plan)
        # End-of-quarter synthesis can see this quarter's completed economic experience.
        # It is stored separately, available starting next month, and cannot alter balances.
        reflection_id = None
        if month % 3 == 0:
            quarter_sources = [self.store.get('profile', 'fixed')]
            for source_month in range(month - 2, month + 1):
                quarter_sources.extend(month_episode(self.store, source_month))
            reflection_payload = dict(sources=quarter_sources, quarter=month // 3,
                                      start_month=month - 2, end_month=month,
                                      environment_contract=self.environment.contract())
            reflection = self._call('reflect', key + '_reflection', month, reflection_payload)
            saved = self.store.put('interpretation', key + '_reflection', month, reflection, month + 1)
            self.store.put('audit', key + '_reflection', month,
                           check_claims(reflection['claims'], quarter_sources))
            reflection_id = saved['id']
        result = dict(status='COMPLETE', month=month, first_choice_feasible=first_valid,
                      attempts=attempt + 1, executed=True, month_advanced=True,
                      execution_id=execution['id'], reflection_id=reflection_id)
        self.store.put('event', key + '_complete', month, result)
        return result
