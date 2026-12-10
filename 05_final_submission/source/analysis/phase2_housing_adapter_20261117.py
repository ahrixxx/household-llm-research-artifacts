"""Frozen observed-rent scenario; v19 debt and member pension inputs retained."""
import json,hashlib
from phase2_debt3_adapter_20261117 import Debt3Inputs,ROOT,read
OUT=ROOT/'outputs/phase2_housing_connected_20261117'
SOURCE=ROOT/'outputs/phase2_housing700_followup_20261117/households_private.jsonl'
def validated_rows():
 rows=read(SOURCE);result={}
 for r in rows:
  rid=r['record_id']
  if rid in result:raise ValueError('Duplicate housing ID')
  amount=r['candidate_monthly_rent_krw']
  if amount is None:
   if r['status']!='MONTHLY_ZERO_OR_MISSING_REVIEW' or r['history']['25']['rent_manwon']!=0:raise ValueError('Unresolved rent cannot be imputed')
   amount=0 # Explicit observed zero, retained with uncertainty; never missing->zero.
  if type(amount)is not int or amount<0:raise ValueError('Invalid rent')
  result[rid]=dict(amount_krw=amount,status=r['status'])
 if len(result)!=700:raise ValueError('Housing population incomplete')
 return result

def freeze():
 rows=validated_rows();OUT.mkdir(parents=True,exist_ok=True)
 c=dict(version='housing_v20',households=700,positive_rent_households=sum(x['amount_krw']>0 for x in rows.values()),flagged_zero_households=sum(x['status']=='MONTHLY_ZERO_OR_MISSING_REVIEW' for x in rows.values()),payload_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),source=str(SOURCE.relative_to(ROOT)),months=24,conditions=['B','C','D0','D1'],paid_calls=0)
 p=OUT/'contract.json'
 if p.exists() and json.loads(p.read_text())!=c:raise ValueError('Frozen rent contract changed')
 p.write_text(json.dumps(c,indent=2))

class HousingInputs(Debt3Inputs):
 def __init__(self):
  super().__init__();self.rent_contract=json.loads((OUT/'contract.json').read_text())
  if hashlib.sha256(SOURCE.read_bytes()).hexdigest()!=self.rent_contract['payload_sha256']:raise ValueError('Rent hash mismatch')
  self.rent_rows=validated_rows()
  if self.rent_rows.keys()!=self.policies.keys():raise ValueError('Rent/household IDs differ')
 def rent_claim(self,rid,month):
  if type(month)is not int or not 1<=month<=24:raise ValueError('Rent month outside horizon')
  return self.rent_rows[rid]['amount_krw']
 def environment(self,household,condition):
  from phase2_integrated_v20.environment import Environment
  p=self.policies[household['record_id']]
  return Environment(household,self.market,condition,p['ui_schedule'],p['payment_schedules_by_condition'][condition],p['expiry_D1'] if condition=='D1' else [None]*24,p['priority_caps'],self)
if __name__=='__main__':freeze();print('700 rent inputs frozen; no calls')
