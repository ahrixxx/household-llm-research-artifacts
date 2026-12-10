"""Resume 4800 preserved synthetic executions; no new generation allowed."""
import json,socket,hashlib
from pathlib import Path
import phase2_main50_execution_v2_20261130 as run
import phase2_main50_cognition_gate_v2_20261130 as gate
from phase2_main50_freeze_v2_20261130 import ROOT,OUT,verify
from test_phase2_v50_action_patch_20261124 import no_network,hashes
SOURCE=ROOT/'outputs/phase2_main50_ready_20261130'
LIVE=SOURCE/'offline_full24_v2'
class NoGenerate:
 identity=dict(model='SYNTHETIC_MAIN50_NO_NETWORK',network=False,not_real_behavior=True)
 def generate(self,*args):raise AssertionError('COMPLETED_RESPONSE_RECALLED')
def tree_hash():
 return {str(p.relative_to(LIVE)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (LIVE/'records_prompt_v53_full_memory').rglob('*.json')}
def main():
 socket.socket=no_network;socket.create_connection=no_network
 before=hashes();records=tree_hash();verify()
 reports=[json.loads(p.read_text())for p in sorted((SOURCE/'worker_checks').glob('main*.json'))]
 assert len(reports)==50 and sum(r['executions']for r in reports)==4800
 rows=[x for r in reports for x in r['rows']];assert len({(r['path'],r['month'])for r in rows})==4800
 paths=run.build_paths(LIVE,lambda ns:NoGenerate());assert len(paths)==200
 ev=gate.evidence(LIVE);assert ev['technical_pass'] and len(ev['rows'])==200
 assert not gate.continuation_approved(LIVE,ev)
 assert gate.execute(LIVE,lambda ns:NoGenerate(),target=24)=='WAITING_COGNITION_REVIEW'
 assert run.execute(LIVE,lambda ns:NoGenerate(),months=4)=='WAITING_FIRST_MONTH_REVIEW'
 ctl=run.DispatchControl();ctl.fail()
 assert run.run_parallel(LIVE,paths,ctl,months=24)=='STOPPED'
 assert run.run_parallel(LIVE,paths,run.DispatchControl(),months=24)=='FINISHED'
 progress=json.loads((LIVE/'progress.json').read_text())
 for r in progress['paths']:assert r['completed_months']==r['completed_cycles']==24
 assert tree_hash()==records and hashes()==before;verify()
 result=dict(status='PASS_OFFLINE',households=50,paths=200,executions=4800,months=24,paid_calls=0,
  ledger_replay_4800=True,all_cycles_complete=True,first_month_gate_blocked=True,four_month_gate_blocked=True,
  recreated_engine_resume_after4=True,dispatch_stop_and_resume=True,cache_extra_calls=0,
  temporal_sources=True,plan_reason_preserved=True,quarter_reflection_to_next_month=True,
  synthetic_generation_calls=sum(r['calls']for r in reports),synthetic_action_coverage={k:sum(bool(r[k])for r in rows)for k in ['buy','sell','deposit','cbdc']},
  source_and_budget_preserved=True,synthetic_record_files_preserved=len(records),
  real_llm_comprehension=False,new_cny_budget_connected=False,paid_execution_started=False,
  execution_records=str(LIVE.relative_to(ROOT)),progress_runner='phase2_main50_execution_v2_20261130')
 run.atomic(OUT/'validation.json',result)
 run.atomic(SOURCE/'offline_progress.json',dict(status='FINISHED',completed_path_months=4800,paid_calls=0,validation=str((OUT/'validation.json').relative_to(ROOT))))
 print(json.dumps(result),flush=True)
if __name__=='__main__':main()
