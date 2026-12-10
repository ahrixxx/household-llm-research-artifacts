"""Forty lossless repairs and exactly one explicitly approved retry per remaining hold."""
import json,sys,tempfile,subprocess
from pathlib import Path
import phase2_main50_held_resume_20261204 as prior
repair=prior.repair;engine=repair.engine;base=prior.base;launch=prior.launch;LIVE=prior.LIVE
OUT=LIVE/'held_retry55_20261204'
APPROVAL='남은 해당 요청만 각 1회 추가 유료 재시도 승인'
BASE_CALL=None;TARGETS={}

def targets():
 repaired={x['path']for x in json.loads((repair.OUT/'repairs.json').read_text())['repairs']}
 rows=json.loads((repair.OUT/'diagnosis.json').read_text());out={}
 for r in rows:
  if r['path']in repaired:continue
  stage=r.get('stage','plan');m=r['month'];key=f'm{m:03d}_'+('p000'if stage=='plan'else'a000')
  out[r['path']]=dict(month=m,stage=stage,key=key,source=r.get('key'),reason=r['category'],retry=key+'_user_held_retry_20261204')
 assert len(out)==55 and len(repaired)==40
 return out

def call(self,stage,key,month,payload):
 name=self.store.namespace['household']+'_'+self.store.namespace['condition'];row=TARGETS.get(name)
 if row and (month,stage,key)==(row['month'],row['stage'],row['key']):
  p=engine.clone(payload)
  feedback=dict(user_authorization=APPROVAL,maximum_extra_attempts=1,reason=row['reason'],instruction='사용자가 이 요청만 추가 1회 재응답을 승인했다. 동일 정보와 상태에서 출력 계약의 필수 항목을 빠짐없이 제출한다. 계획에는 alternative_action과 schedule의 완전한 행동표가 각각 필요하다. 주거비 합계는 세부액과 일치해야 하며 선택 변경은 허용 경로만 사용한다. 행동·금액은 스스로 판단하며 시스템이 보충하지 않는다. 추가 자동 재응답은 없다.')
  if row['source']:
   feedback['original_response_id']='response/'+row['source'];feedback['raw_response']=self.store.get('response',row['source'])['data']['raw_text']
  p['format_feedback']=feedback
  value=self._call_once(stage,row['retry'],month,p)
  self.store.put('audit',key+'_response_origin_held_20261204',month,dict(final_response_id='response/'+row['retry'],user_authorization=APPROVAL,maximum_extra_attempts=1,original_responses_and_reservations_preserved=True))
  return value
 return BASE_CALL(self,stage,key,month,payload)

def install():
 global BASE_CALL,TARGETS
 repair.install();TARGETS=targets();BASE_CALL=engine.MonthlyEngine._call;engine.MonthlyEngine._call=call

def verify():
 OUT.mkdir(exist_ok=True);v=json.loads((prior.OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE' and len(v['tested'])==40 and v['repair_sha']==base.sha(repair.__file__) and v['repairs_sha']==base.sha(repair.OUT/'repairs.json')
 install()
 with launch.run.run_lock(LIVE):
  original=json.loads((prior.OUT/'preservation.json').read_text())
  for p,h in original.items():assert base.sha(LIVE/p)==h
  holds=json.loads((LIVE/'isolated_path_holds.json').read_text());assert holds==v['holds'];manifest=[]
  auth=json.loads((launch.PREP/'authorization.json').read_text());budget=json.loads((LIVE/'budget_cny.json').read_text())
  with tempfile.TemporaryDirectory()as td:
   root=Path(td);subprocess.run(['/bin/cp','-cR',str(LIVE/'records_prompt_v53_full_memory'),str(root/'records_prompt_v53_full_memory')],check=True,capture_output=True);ids={}
   for d in (root/'records_prompt_v53_full_memory').iterdir():
    j=json.loads((d/'config/run.json').read_text());ids[base.digest(j['namespace'])]=j['data']['model']
   paths=launch.run.build_paths(root,lambda ns:base.prior.base.NoCall(ids[base.digest(ns)]))
   for name,row in TARGETS.items():
    en,env=next((e,v)for n,e,v in paths if n==name);m=row['month'];assert not en.store.get('request',row['retry'])
    try:en.step(env.observe(en.store.get('state',f'm{m-1:03d}_close')['data'],m))
    except engine.UnknownCallOutcome:pass
    req=en.store.get('request',row['retry'])['data'];q=engine.clone(req);assert q['context'].pop('format_feedback')['maximum_extra_attempts']==1
    assert q==en.store.get('request',row['key'])['data'] and not en.store.get('response',row['retry'])
    pk=base.digest(dict(namespace=en.store.namespace,request=req,authorization=base.digest(auth)))
    assert pk not in budget['requests'] and not list((LIVE/'provider_journal').glob('*/request/'+pk+'.json'))
    manifest.append(dict(path=name,**row,provider_key=pk,economic_inputs_identical=True))
   assert len({x['provider_key']for x in manifest})==55
   for p,h in original.items():assert base.sha(root/p)==h
  for p,h in original.items():assert base.sha(LIVE/p)==h
  launch.run.atomic(OUT/'authorization.json',dict(user_approval=APPROVAL,requests=manifest,maximum_extra_attempts_per_request=1))
  launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',prior_validation_sha=base.sha(prior.OUT/'validation.json'),runtime_sha=base.sha(__file__),repair_sha=base.sha(repair.__file__),holds=holds,requests=manifest,paid_calls=0))
 print('PASS 55 unique retries; economic inputs and originals unchanged',flush=True)

def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE' and v['runtime_sha']==base.sha(__file__) and v['repair_sha']==base.sha(repair.__file__) and v['prior_validation_sha']==base.sha(prior.OUT/'validation.json')
 install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   holds=json.loads((LIVE/'isolated_path_holds.json').read_text());assert holds==v['holds']
   for p,h in json.loads((prior.OUT/'preservation.json').read_text()).items():assert base.sha(LIVE/p)==h
   repaired={r['path']for r in json.loads((repair.OUT/'repairs.json').read_text())['repairs']};assert set(holds)==repaired|set(TARGETS)
   launch.run.atomic(OUT/'holds_original.json',holds);launch.run.atomic(LIVE/'isolated_path_holds.json',{})
   launch.run.atomic(OUT/'applied.json',dict(lossless_repaired=sorted(repaired),approved_once=sorted(TARGETS),originals_preserved=True))
 return launch.execute(24)

if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
