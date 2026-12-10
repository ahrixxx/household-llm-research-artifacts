"""Dependency-injected paid transport boundary, disabled by default; no API client here."""
from datetime import datetime,timezone
from .budget import Budget,execution_settings,safe_offpeak
from phase2_monthly.store import RecordStore,canonical,digest


class BudgetedModel:
    def __init__(self,root,namespace,transport,token_upper_bound,*,live_enabled=False):
        self.identity=execution_settings()
        self.identity['paid_execution_enabled']=live_enabled
        self.enabled=live_enabled
        self.transport=transport
        self.token_upper_bound=token_upper_bound
        self.budget=Budget(root/'budget.json')
        self.store=RecordStore(root/'provider_journal',namespace)
        self.namespace=namespace

    def generate(self,stage,request):
        if not self.enabled:raise RuntimeError('PAID_EXECUTION_DISABLED')
        if not safe_offpeak(datetime.now(timezone.utc)):raise RuntimeError('OUTSIDE_SAFE_OFFPEAK_WINDOW')
        messages=[dict(role='system',content=request['system']),
                  dict(role='user',content=canonical({k:v for k,v in request.items() if k!='system'}))]
        upper=self.token_upper_bound(messages)
        key=digest(dict(namespace=self.namespace,request=request))
        # Reservation is durable BEFORE invoking transport. Exceptions keep full reservation.
        with self.store.lock():
            self.budget.reserve(key,upper)
            self.store.put('request',key,request['month'],dict(messages=messages,input_token_upper_bound=upper))
            result=self.transport(messages)
            self.store.put('response',key,request['month'],result)
            self.budget.settle(key,result['input_tokens'],result['output_tokens'])
            if result['finish_reason']!='stop' or not isinstance(result['text'],str):
                raise RuntimeError('INCOMPLETE_PROVIDER_OUTPUT_PRESERVED_NO_RETRY')
            return result['text']
