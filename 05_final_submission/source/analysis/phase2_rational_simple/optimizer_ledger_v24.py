"""24-month benchmark accounting with the exact LLM v24 payment transition.

No post24 simulation or terminal preference is silently supplied. Scoring is a
diagnostic until a continuation value is explicitly passed by the caller.
"""
from copy import deepcopy
import math
from phase2_integrated_v24.ledger import validate_state
from phase2_integrated_v24.mandatory_payment import CONTRACT


class OptimizerLedger:
    def __init__(self, environment):
        if environment.condition not in ('B', 'C'):
            raise ValueError('B_C_ONLY')
        if environment.contract().get('mandatory_payment_policy') != CONTRACT:
            raise ValueError('V24_COMMON_PAYMENT_REQUIRED')
        self.env = environment

    def evaluate(self, state, month, action):
        if type(month) is not int or not 1 <= month <= 24:
            raise ValueError('24_MONTH_OBSERVATION_ONLY')
        validate_state(state)
        if (state['etf_units'] or state['cbdc_lots'] or any(state['dividend_rights'].values())
            or action['buy_units'] or action['sell_units'] or any(action['cbdc_use_krw'].values())):
            raise ValueError('PORTFOLIO_OUTSIDE_BENCHMARK_SCOPE')
        before, proposed = deepcopy(state), deepcopy(action)
        obs = self.env.observe(state, month)
        opened = self.env.open_month(state, month, obs)
        result = self.env.preview(opened, obs, action)
        assert state == before and action == proposed
        if result['valid']:
            a, c, close = result['action'], result['calculation'], result['closing_state']
            assert result['requested_action'] == proposed
            assert close['cash_krw'] == (opened['cash_krw'] - a['deposit_delta_krw']
                - sum(a['consumption_krw'].values()) - sum(a['other_cash_spending_krw'].values())
                - sum(c['priority']['payments_krw'].values())
                - a['housing_payment_krw']['old_rent_arrears'] - c['late_cost_cash_krw'])
            assert close['deposit_krw'] == opened['deposit_krw'] + a['deposit_delta_krw'] + c['deposit_interest_krw']
        return dict(observation=obs, opened=opened, settlement=result)

    def evaluate_plan(self, initial_state, actions, delta=.9898, terminal_value=None):
        if not 0 < delta <= 1:
            raise ValueError('INVALID_DISCOUNT')
        state, records, score = deepcopy(initial_state), [], 0.0
        for proposed in actions:
            month = state['month_completed'] + 1
            row = self.evaluate(state, month, proposed)
            records.append(row)
            result = row['settlement']
            if not result['valid']:
                return dict(status='INVALID_CHOICE', score=None, records=records, failed_month=month)
            # System-paid current rent is consumption; old rent is not.
            real = result['calculation']['consumption_total_krw'] / (1 if month<=12 else 114.18/111.59) / 10000
            score = score-delta**(month-1)/real if real>0 else -math.inf
            state = result['closing_state']
        consumption_score = score if math.isfinite(score) else None
        continuation = None
        if terminal_value is not None:
            if state['month_completed'] != 24:
                raise ValueError('TERMINAL_VALUE_REQUIRES_MONTH24')
            continuation = terminal_value(deepcopy(state))
            if not math.isfinite(continuation):
                raise ValueError('FINITE_TERMINAL_VALUE_REQUIRED')
            score += delta**24*continuation
        return dict(status='FEASIBLE_FINITE_UTILITY' if math.isfinite(score) else 'FEASIBLE_NONFINITE_UTILITY',
            consumption_score_24=consumption_score,
            score=score if math.isfinite(score) else None, records=records, closing_state=state,
            terminal_value=continuation, terminal_value_specified=terminal_value is not None,
            production_objective_ready=terminal_value is not None and math.isfinite(score),
            global_optimum_certified=False)
