"""Prepare by default. Explicit run authorization + exact reviews required for paid use."""
import argparse,getpass,hashlib,json,os,sys,signal
from shutil import disk_usage
from pathlib import Path
from decimal import Decimal
from datetime import datetime,timezone
import phase2_main50_execution_v2_20261130 as run
import phase2_main50_cognition_gate_v2_20261130 as gate
from phase2_main50_freeze_v2_20261130 import verify as verify_core,OUT as CORE
from phase2_main50_budget_cny_20261130 import Budget,safe_offpeak,amount
from phase2_main50_paid_v2_20261130 import AuthorizedModel
from phase2_integrated_v53.store import digest
ROOT=run.ROOT;PREP=ROOT/'outputs/phase2_main50_launch_preparation_v2_20261130';LIVE=ROOT/'outputs/phase2_main50_v53_live'
CAP='2400'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def inputs_digest():
 rows=[]
 for pid,c,pf,e in run.environments():
  rows.append(dict(household=pid,condition=c,profile=pf,initial=e.initial_state(),contract=e.contract(),market=e.market,ui=e.ui,pay=e.pay,insurance=[e.insurance.get(e.record_id,m,c)for m in range(1,25)]))
 return digest(rows)
def settings():
 return dict(provider='deepseek',base_url='https://api.deepseek.com',model='deepseek-flash',documented_version='DeepSeek-V4.1-Flash-1017',thinking_mode='enabled',reasoning_effort='high',max_output_tokens=32768,temperature=None,response_format='json_object',timeout_seconds=600,automatic_transport_retries=0,offpeak_guard_seconds=660,paid_execution_enabled=False,pricing_checked='2026-11-30',currency='CNY')
def prepare():
 verify_core();validation=json.loads((CORE/'validation.json').read_text())
 assert validation['status']=='PASS_OFFLINE'and validation['executions']==4800
 cost=json.loads((PREP/'cost_preflight.json').read_text());assert cost['no_cache_plus50percent_cny']<Decimal(CAP)
 files=[Path(__file__),ROOT/'analysis/phase2_main50_paid_v2_20261130.py',ROOT/'analysis/phase2_main50_budget_cny_20261130.py',ROOT/'analysis/phase2_main50_cost_20261130.py',ROOT/'code/phase1_rag_llm/deepseek_observable_transport_v1.py',ROOT/'code/phase1_rag_llm/phase1_llm_v1.py',CORE/'manifest.json',CORE/'validation.json',PREP/'cost_preflight.json',PREP/'cost_rows.json']
 run.atomic(PREP/'transport_settings.json',settings());files.append(PREP/'transport_settings.json')
 proof=dict(version='main50_v53_independent_cny_prepared_not_authorized',root=str(LIVE),input_sha256=inputs_digest(),frozen_sha256={str(p.resolve().relative_to(ROOT)):sha(p)for p in files},minimum_start_free_bytes=10*1024**3,minimum_dispatch_free_bytes=2*1024**3,proposed_main_cap_cny=CAP,separate_unspent_validation_allowance_cny='600',proposed_total_new_budget_cny='3000',past_spending_included=False,paths=200,months=24,first_month_gate=True,four_month_gate=True,paid_calls=0)
 path=PREP/'preparation.json'
 if path.exists()and json.loads(path.read_text())!=proof:raise ValueError('Preparation differs; version separately')
 run.atomic(path,proof)
 template=dict(paid_execution=False,engine_version='v53_full_memory',root=str(LIVE),currency='CNY',cap_cny=CAP,scope='main50_4conditions_24months_repeat0',preparation_sha256=digest(proof),approval_reference='')
 run.atomic(PREP/'authorization_TEMPLATE.json',template)
 assert not (PREP/'authorization.json').exists()and not (LIVE/'budget_cny.json').exists()
 print('Prepared only; no live budget, authorization or provider request',flush=True)
def verify_preparation():
 verify_core();p=json.loads((PREP/'preparation.json').read_text())
 for f,h in p['frozen_sha256'].items():
  if sha(ROOT/f)!=h:raise RuntimeError('FROZEN_LAUNCH_INPUT_CHANGED:'+f)
 if inputs_digest()!=p['input_sha256']:raise RuntimeError('MAIN50_ECONOMIC_INPUT_CHANGED')
 return p
def check_authorization(auth,p):
 expected=dict(paid_execution=True,engine_version='v53_full_memory',root=str(LIVE),currency='CNY',cap_cny=CAP,scope='main50_4conditions_24months_repeat0',preparation_sha256=digest(p))
 if any(auth.get(k)!=v for k,v in expected.items())or not auth.get('approval_reference'):raise RuntimeError('NEW_MAIN50_EXECUTION_APPROVAL_REQUIRED')
def remaining_cost():
 completed={}
 for folder in (LIVE/'records_prompt_v53_full_memory').glob('*'):
  p=folder/'config/run.json'
  if not p.exists():continue
  ns=json.loads(p.read_text())['namespace'];month=0
  for m in range(1,25):
   if not (folder/'event'/f'm{m:03d}_complete.json').exists():break
   month=m
  completed[ns['household'],ns['condition']]=month
 rows=json.loads((PREP/'cost_rows.json').read_text())
 return sum(Decimal(str(r['no_cache_cny'])) for r in rows if r['month']>completed.get((r['household'],r['condition']),0))*Decimal('1.5')
def execute(target):
 p=verify_preparation();auth_path=PREP/'authorization.json'
 if not auth_path.exists():raise RuntimeError('NO_AUTHORIZATION_NO_PAID_CALL')
 auth=json.loads(auth_path.read_text());check_authorization(auth,p)
 if target==24 and not gate.continuation_approved(LIVE,gate.evidence(LIVE)):return 'WAITING_COGNITION_REVIEW'
 if not safe_offpeak(datetime.now(timezone.utc)):return 'OFFPEAK_REQUIRED_NO_NEW_CALL'
 if disk_usage(ROOT).free<10*1024**3:raise RuntimeError('START_REQUIRES_10GIB_FREE_NO_PAID_CALL')
 budget=Budget(LIVE/'budget_cny.json',CAP);budget.initialize()
 snapshot=budget.snapshot();headroom=Decimal(CAP)-Decimal(snapshot['total_cny'])
 # Budget reserves peak-priced UTF-8 upper bounds for each live request; this
 # separate forecast guard stops if the remaining main run no longer fits.
 if snapshot['halted']or remaining_cost()>headroom:raise RuntimeError('REMAINING_COST_REVIEW_REQUIRED')
 cfg=json.loads((PREP/'transport_settings.json').read_text())
 sys.path.insert(0,str(ROOT/'code/phase1_rag_llm'))
 from deepseek_observable_transport_v1 import DeepSeekTransport
 key=getpass.getpass('DeepSeek API key (hidden): ');os.environ['DEEPSEEK_API_KEY']=key
 control=run.DispatchControl()
 for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda *_:control.fail())
 try:return gate.execute(LIVE,lambda ns:AuthorizedModel(LIVE,ns,DeepSeekTransport(cfg),control,auth,cfg),target=target,workers=8,control=control)
 finally:os.environ.pop('DEEPSEEK_API_KEY',None)
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--execute',action='store_true');ap.add_argument('--target',choices=[1,4,24],type=int,default=1);a=ap.parse_args()
 if a.execute:print(execute(a.target),flush=True)
 else:prepare()
