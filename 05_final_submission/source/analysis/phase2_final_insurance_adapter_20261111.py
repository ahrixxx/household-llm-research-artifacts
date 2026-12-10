"""Final-experiment insurance input adapter. No API calls or pilot mutation."""
from pathlib import Path
import hashlib,json

DEFAULT=Path(__file__).resolve().parents[1]/'outputs/phase2_final_insurance_inputs_v2_20261112'
INCOME_BASIS='tax_net_before_national_pension_and_health'

class InsuranceInputs:
    def __init__(self, directory=DEFAULT):
        self.directory=Path(directory)
        self.manifest=json.loads((self.directory/'manifest.json').read_text())
        if self.manifest.get('version')!='final_insurance_simplified_v2_20261112':
            raise ValueError('Superseded or unreviewed insurance version; v1 pension protection failed')
        for name,digest in self.manifest['payload_sha256'].items():
            if hashlib.sha256((self.directory/name).read_bytes()).hexdigest()!=digest:
                raise ValueError('Insurance input hash mismatch: '+name)
        self.rows={}
        for line in (self.directory/'monthly_insurance_private.jsonl').read_text().splitlines():
            r=json.loads(line);key=(r['record_id'],r['month'])
            if key in self.rows:raise ValueError('Duplicate insurance row')
            self.rows[key]=r
        self.held=set(self.manifest['held_record_ids'])

    def get(self,record_id,month,condition):
        if condition not in self.manifest['conditions']:raise ValueError('Unsupported insurance condition')
        if record_id in self.held:raise ValueError('Household on insurance hold; do not execute')
        if type(month)is not int or not 1<=month<=18:raise ValueError('Invalid month')
        return dict(self.rows[(record_id,month)])

    def settle(self,state,record_id,month,condition,*,income_basis):
        """Call once after income + approved asset flows, outside consumption.
        State must be persisted with returned settlement markers for restart safety.
        cash_krw excludes restricted CBDC. Returns a new state, never mutates input.
        """
        if income_basis!=INCOME_BASIS:
            raise ValueError('Income already net of insurance or unspecified; double-deduction risk')
        row=self.get(record_id,month,condition)
        if state.get('record_id')!=record_id or state.get('condition')!=condition:
            raise ValueError('State household/condition mismatch')
        markers=list(state.get('insurance_settled_months',[]))
        if month in markers:raise ValueError('Insurance already settled this month')
        cash=state['cash_krw'];amount=row['total_insurance_cash_outflow_krw']
        if not isinstance(cash,(int,float))or cash<amount:
            raise ValueError('Insufficient unrestricted cash; do not clip burden or use CBDC')
        result=dict(state)
        result['cash_krw']=cash-amount
        result['insurance_settled_months']=markers+[month]
        return result,{'month':month,'national_pension_krw':row['national_pension_outflow_krw'],
                       'health_and_care_krw':row['health_and_care_outflow_krw'],
                       'cash_outflow_krw':amount,'consumption_krw':0,'new_pension_income_krw':0}
