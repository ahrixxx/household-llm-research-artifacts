"""Announced net incomes only; immutable economic ledger and no future markets."""
from copy import deepcopy
from decimal import Decimal
from phase2_etf_bridge_20261119 import ETFEnvironment
from phase2_integrated_v24.environment import rounded
from phase2_v33_arithmetic_review_v2_20261120 import scan

OUTFLOW_FIELDS=('consumption_cash_krw','other_cash_spending_total_krw','insurance_cash_krw','debt_cash_krw','old_rent_arrears_paid_krw','late_cost_cash_krw')

class NetIncomeEnvironment(ETFEnvironment):
    def income_schedule(self):
        annual=Decimal(self.h['income']['after_loss_annual_krw']);rows=[]
        for m in range(1,25):
            ins=self.insurance.get(self.record_id,m,self.condition)
            remaining=rounded(annual*m/12)-rounded(annual*(m-1)/12)
            deduction=ins['pension_payroll_krw']+ins['health_payroll_krw']
            net=remaining+self.ui[m-1]-deduction
            rows.append(dict(month=m,net_household_income_krw=net,cash_basic_income_krw=self.pay[m-1] if self.condition=='C' else 0,net_cash_income_krw=net+(self.pay[m-1] if self.condition=='C' else 0),cbdc_grant_krw=self.pay[m-1] if self.condition in ['D0','D1'] else 0,ui_already_included_krw=self.ui[m-1],payroll_already_deducted_krw=deduction))
        return rows
    def contract(self):
        c=super().contract();c['available_income_schedule']=self.income_schedule()
        c['income_presentation']='1–24개월 모두 원천공제 후 가구소득. net_cash_income은 현금 기본소득까지 포함. 지급/실업급여/원천공제를 다시 더하거나 빼지 않는다. 잔액·자산매각·금융수익과 별개인 공지 시나리오 일정.'
        return c
    def public_observation(self,observed):
        """Model view; ledger's observation remains saved separately and unchanged."""
        o=deepcopy(observed);row=self.income_schedule()[o['month']-1]
        o['income_krw']=row['net_household_income_krw'];o['income_basis']='after_scenario_payroll_deductions'
        o['available_income']=deepcopy(row)
        for event in o['events']:
            if event['id']=='mandatory_insurance':
                event['text']='현재 제시된 가구소득과 월초현금은 원천공제 후다. payroll 항목은 이미 차감한 산출내역이며 다시 빼지 않는다. 직접납부 보험·부채만 별도 청구이며 기존 의무납부 규칙을 적용한다.'
                event['facts']['income_basis']='after_scenario_payroll_deductions'
                event['facts']['insurance']['required_income_basis']='원장 산출내역은 원자료 정의를 사용하되 현재 제시된 가구소득은 공제 후'
            if event['id']=='current_environment':
                event['facts'].pop('remaining_income_krw',None)
                event['facts']['net_household_income_krw']=row['net_household_income_krw']
                event['text']='당월 가구소득은 실업급여 포함·원천공제 후 금액. 같은 공제를 다시 빼지 않는다. 현금 기본소득은 별도 항목이지만 월초현금에는 이미 반영됐다.'
        return o
    def public_profile(self,profile):
        p=deepcopy(profile);p['scenario'].pop('remaining_income_annual_krw',None)
        p['scenario']['income_basis']='공제 후 월별 소득은 available_income_schedule 참조. 역사적 소득과 현재 가용액을 구분.'
        return p
    def cashflow_truth(self,month,preview):
        end=max((i for i,u in enumerate(self.ui,1) if u),default=0)
        ref=end+1 if month<=end<24 else month
        if not preview['valid']:return None
        net=self.income_schedule()[ref-1]['net_cash_income_krw']
        out=sum(preview['calculation'][k] for k in OUTFLOW_FIELDS)
        return dict(reference_month=ref,net_cash_income_krw=net,current_cash_outflow_krw=out,balance_before_saving_krw=net-out)
    def assess_cashflow(self,decision,observed,preview):
        expected=self.cashflow_truth(observed['month'],preview);answer=decision.get('cashflow_check')
        if expected is None:return dict(status='INVALID_ACTION_NOT_ASSESSED',answer=answer,automatic_correction=False)
        details={k:dict(expected=v,answer=answer.get(k) if isinstance(answer,dict) else None,matches=isinstance(answer,dict) and type(answer.get(k)) is int and answer[k]==v)for k,v in expected.items()}
        return dict(status='PASS' if all(r['matches']for r in details.values()) else 'MISMATCH',details=details,explicit_prose_equations=scan(decision.get('explanation',{}).get('text','')+'\n'+decision.get('asset_payment_reason','')),automatic_correction=False,reanswer_requested=False,prose_status='NOT_AUTOMATICALLY_CERTIFIED_REQUIRES_SEMANTIC_REVIEW',interpretation='Current executed cash spending held fixed; not actual future spending, solvency or market forecast')
