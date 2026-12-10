"""Offline-testable durable spending reservations. No credentials/network imports."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import fcntl, json, os, tempfile
from pathlib import Path

USD_CAP=Decimal('25')
KRW_PER_USD_WITH_BUFFER=Decimal('1760') # 1600 rate allowance x1.10 fees/buffer, not an FX quote
PEAK_INPUT_PER_MILLION=Decimal('0.30')
PEAK_OUTPUT_PER_MILLION=Decimal('1.20')
MAX_OUTPUT_TOKENS=32768


def cost(input_tokens, output_tokens):
    if any(type(x) is not int or x<0 for x in (input_tokens,output_tokens)):
        raise ValueError('nonnegative integer token counts required')
    return (input_tokens*PEAK_INPUT_PER_MILLION+output_tokens*PEAK_OUTPUT_PER_MILLION)/1000000


def safe_offpeak(now):
    """Conservative UTC weekday schedule; do not assume holiday discounts."""
    if now.tzinfo is None:raise ValueError('timezone required')
    now=now.astimezone(timezone.utc)
    # Include all instants through 660-second timeout/guard window.
    for secs in range(661):
        t=now+timedelta(seconds=secs)
        if t.weekday()<5 and (1<=t.hour<4 or 6<=t.hour<10):return False
    return True


class Budget:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)

    @contextmanager
    def locked(self):
        with self.path.with_suffix('.lock').open('a') as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            state=json.loads(self.path.read_text()) if self.path.exists() else dict(cap_usd=str(USD_CAP),requests={})
            if state['cap_usd']!=str(USD_CAP):raise ValueError('budget contract changed')
            try:
                yield state
                fd,tmp=tempfile.mkstemp(dir=self.path.parent,prefix='.budget-')
                try:
                    with os.fdopen(fd,'w') as handle:
                        handle.write(json.dumps(state,sort_keys=True));handle.flush();os.fsync(handle.fileno())
                    os.replace(tmp,self.path)
                    d=os.open(self.path.parent,os.O_RDONLY)
                    try:os.fsync(d)
                    finally:os.close(d)
                finally:
                    if os.path.exists(tmp):os.unlink(tmp)
            finally:fcntl.flock(f,fcntl.LOCK_UN)

    def reserve(self,request_id,input_token_upper_bound,max_output=MAX_OUTPUT_TOKENS):
        amount=cost(input_token_upper_bound,max_output)
        with self.locked() as s:
            if s.get('halted'):raise RuntimeError('BUDGET_HALTED_RECONCILIATION_REQUIRED')
            if request_id in s['requests']:raise ValueError('duplicate or unknown request: no replay')
            used=sum((Decimal(v['charge_or_reservation_usd']) for v in s['requests'].values()),Decimal(0))
            if used+amount>USD_CAP:raise RuntimeError('BUDGET_EXHAUSTED_BEFORE_DISPATCH')
            s['requests'][request_id]=dict(status='RESERVED_OR_OUTCOME_UNKNOWN',charge_or_reservation_usd=str(amount),reserved_usd=str(amount))
        return amount

    def settle(self,request_id,input_tokens,output_tokens):
        amount=cost(input_tokens,output_tokens) # charge peak/no-cache even if actual price lower
        with self.locked() as s:
            r=s['requests'][request_id]
            if r['status']!='RESERVED_OR_OUTCOME_UNKNOWN':raise ValueError('already settled')
            exceeded=amount>Decimal(r['reserved_usd'])
            if exceeded:
                s['halted']=True
                r.update(status='USAGE_EXCEEDS_RESERVATION',charge_or_reservation_usd=str(amount))
            else:
                r.update(status='SETTLED_CONSERVATIVE_PEAK_NO_CACHE',charge_or_reservation_usd=str(amount))
        if exceeded:
            raise RuntimeError('USAGE_EXCEEDS_RESERVATION: halt all dispatch')



def execution_settings():
    return dict(provider='deepseek',base_url='https://api.deepseek.com',model='deepseek-flash',
                documented_version='DeepSeek-V4.1-Flash-1017',thinking='enabled',reasoning_effort='high',
                max_output_tokens=MAX_OUTPUT_TOKENS,temperature=None,timeout_seconds=600,
                automatic_transport_retries=0,offpeak_guard_seconds=660,
                usd_cap=str(USD_CAP),krw_estimate_at_buffered_rate=str(USD_CAP*KRW_PER_USD_WITH_BUFFER),
                fx_and_fee_assumption='1600 KRW/USD times1.10; recheck before live, not an exchange-rate guarantee',
                reservation_prices='peak, cache-miss, including reasoning output; unknown outcomes retain full reservation',
                paid_execution_enabled=False,pricing_checked='2026-11-08',
                pricing_source='https://api-docs.deepseek.com/quick_start/pricing/')
