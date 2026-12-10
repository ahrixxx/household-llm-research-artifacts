"""Versioned shared information and settlement bridge; no provider or launcher."""
from pathlib import Path
from copy import deepcopy, copy
import hashlib
import json
import math
import numpy as np
from phase2_integrated_v24.environment import Environment
from phase2_integrated_v24.ledger import ReferenceLedger, validate_state
from phase2_rational_simple.optimizer_ledger_v24 import OptimizerLedger as SafeLedger

ROOT = Path(__file__).resolve().parents[1]
INFO = ROOT/'outputs/phase2_etf_information_20261119'


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


class Information:
    def __init__(self, root=INFO):
        root=Path(root)
        v=json.loads((root/'validation.json').read_text())
        for name,key in [('common_information.json','common_information_sha256'),('llm_information_card.md','llm_card_sha256')]:
            if sha(root/name)!=v[key]:raise ValueError('SHARED_INFORMATION_HASH_MISMATCH')
        self.data=json.loads((root/'common_information.json').read_text())
        self.card=(root/'llm_information_card.md').read_text()
        self.hashes={n:sha(root/n) for n in ['common_information.json','llm_information_card.md']}
        if self.data['as_of']!='2022-12-31' or self.data['ticker']!='360750':raise ValueError('WRONG_INFORMATION_CONTRACT')
    def payload(self):
        return dict(parameters=deepcopy(self.data),human_information_card=self.card,sha256=deepcopy(self.hashes))
    def quadrature(self, n=5):
        z,w=np.polynomial.hermite.hermgauss(n)
        d=self.data
        gross=np.exp(d['monthly_log_total_return_mean']+math.sqrt(2)*d['monthly_log_total_return_sd']*z)
        return gross,w/math.sqrt(math.pi)
    def transition(self, safe, risky, old_right, month, gross):
        """KRW or any common monetary unit. Rights are not spendable today.

        Safe/risky are AFTER this month's spending/trading. Old rights arrive
        at month end only; newly earned rights are paid in the following month.
        """
        cal=(month-1)%12+1;d=self.data
        record=cal in d['expected_record_months'];pay=cal in d['expected_cash_payment_months']
        if not pay and np.any(np.asarray(old_right)!=0):raise ValueError('UNEXPECTED_PENDING_RIGHT')
        q=d['quarterly_distribution_yield'] if record else 0.
        price_value=risky*gross/(1+q)
        right=price_value*q
        liquid=safe*1.02**(1/12)+price_value+(old_right if pay else 0)
        return liquid,right


class ETFEnvironment(Environment):
    @classmethod
    def wrap(cls, existing, info=None):
        obj=cls.__new__(cls);obj.__dict__=copy(existing.__dict__)
        obj.etf_information=info or Information()
        return obj
    def contract(self):
        c=super().contract()
        c['shared_etf_information']=self.etf_information.payload()
        c['etf_information_bridge_sha256']=sha(Path(__file__))
        c['financial_comprehension_terms']['qualification']='기존 잔액·납부 제약 유지. 공통 기대 정보는 확정 수익이 아니며 매수·보유·매도를 선택한다.'
        return c


class ETFOptimizerLedger(SafeLedger):
    """Same actual settlement as LLM. Never use realized closing prices to plan."""
    def __init__(self,environment):
        super().__init__(environment)
        if not isinstance(environment,ETFEnvironment):raise ValueError('SHARED_ETF_ENVIRONMENT_REQUIRED')
        self.information=environment.etf_information
    def planning_preview(self,state,month,action):
        # Base monthly ledger stops BEFORE actual price gain/dividend settlement.
        obs=self.env.observe(state,month);opened=self.env.open_month(state,month,obs)
        result=ReferenceLedger.preview(self.env,opened,obs,deepcopy(action))
        return dict(observation=obs,opened=opened,settlement=result)
    def evaluate(self,state,month,action):
        if type(month)is not int or not 1<=month<=24:raise ValueError('24_MONTHS_ONLY')
        validate_state(state)
        if state['cbdc_lots'] or any(action['cbdc_use_krw'].values()):raise ValueError('C_ONLY_PORTFOLIO')
        before=deepcopy(state);proposed=deepcopy(action)
        obs=self.env.observe(state,month);opened=self.env.open_month(state,month,obs)
        result=self.env.preview(opened,obs,action)
        assert state==before and action==proposed
        if result['valid']:
            a=result['action'];s=result['closing_state'];c=result['calculation']
            assert result['requested_action']==proposed
            assert s['etf_units']==opened['etf_units']+a['buy_units']-a['sell_units']
            assert s['cash_krw']==opened['cash_krw']+c['sale_gross_krw']-c['sell_fee_krw']-a['deposit_delta_krw']-c['cash_required_krw']+c['dividend_cash_krw']
            assert s['deposit_krw']==opened['deposit_krw']+a['deposit_delta_krw']+c['deposit_interest_krw']
            assert c['liquid_asset_identity_residual_krw']==0
        return dict(observation=obs,opened=opened,settlement=result)
    def evaluate_plan(self,*args,terminal_value=None,**kwargs):
        if terminal_value is not None:raise ValueError('DO_NOT_REUSE_SAFE_ASSET_TERMINAL_WITH_ETF')
        out=super().evaluate_plan(*args,terminal_value=None,**kwargs)
        out['production_objective_ready']=False
        out['interpretation']='실제 집행 대사/진단. 실현 미래를 알고 고른 최적해가 아님.'
        return out


def build_one_path(root,model):
    """Dependency-injected LLM path, mini01 C only; no provider created here."""
    from phase2_v24_mandatory_payment_20261119 import environments
    from phase2_integrated_v24.engine import MonthlyEngine,EngineConfig
    pid,c,profile,base=next(x for x in environments()if x[0]=='mini01'and x[1]=='C')
    e=ETFEnvironment.wrap(base)
    engine=MonthlyEngine(Path(root),dict(household=pid,condition=c,repeat=0),profile,
                         e.initial_state(),EngineConfig.study(24),e,model)
    return engine,e,ETFOptimizerLedger(e)
