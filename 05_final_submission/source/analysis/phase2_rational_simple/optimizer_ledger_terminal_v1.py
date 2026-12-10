"""Nonfinite terminal economics must not erase an observed 24-month history."""
from copy import deepcopy
import math
from .optimizer_ledger_v24 import OptimizerLedger as CommonLedger
from .model import DELTA

class OptimizerLedger(CommonLedger):
    def evaluate_plan(self,initial_state,actions,delta=DELTA,terminal_value=None):
        result=super().evaluate_plan(initial_state,actions,delta=delta,terminal_value=None)
        if result['status']=='INVALID_CHOICE' or terminal_value is None:return result
        if result['closing_state']['month_completed']!=24:raise ValueError('MONTH24_TERMINAL_REQUIRED')
        terminal=terminal_value(deepcopy(result['closing_state']))
        if not isinstance(terminal,dict) or 'status' not in terminal:raise ValueError('STRUCTURED_TERMINAL_RESULT_REQUIRED')
        result.update(terminal_evaluation=terminal,terminal_value_specified=True,production_objective_ready=False)
        if terminal['finite']:
            if not math.isfinite(terminal['value']):raise ValueError('INCONSISTENT_TERMINAL_VALUE')
            result['terminal_value']=terminal['value']
            if result['score'] is not None:result['score']+=delta**24*terminal['value']
        else:
            result['score']=None
            result['status']=terminal['status']
        result['observation_completed']=True
        # Global scope and solver certification are independent of accounting.
        return result
