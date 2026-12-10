"""Offline only: real saved actions, engine integration, invalid patches, preservation."""
import copy, hashlib, json, socket, tempfile
from pathlib import Path
from phase2_integrated_v50.action_patch import baseline, materialize, materialize_response, encode_action, prepare_request
from phase2_integrated_v50.contracts import zero_action
from phase2_integrated_v49.prompts import build
from test_phase2_v49_balances_20261124 import Model, envs, calls, ROOT
import phase2_v49_execution_20261124 as old
import phase2_v50_execution_20261124 as new

LIVE=ROOT/'outputs/phase2_mini8_v46_full_live_20261124/records_prompt_v46_balances'
OUT=ROOT/'outputs/phase2_v50_action_patch_validation_20261124'
def read(p):return json.loads(p.read_text())
def hashes():
    files=list(LIVE.rglob('*.json'))+list((ROOT/'analysis/phase2_integrated_v49').glob('*.py'))+[ROOT/'outputs/phase2_pilot16_live_20261108/budget.json']
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
def no_network(*a,**k):raise AssertionError('network forbidden in offline test')

class SameModel(Model):
    def __init__(self,ns,compact):super().__init__(ns);self.compact=compact
    def generate(self,stage,request):
        legacy=copy.deepcopy(request);legacy['system']=build(stage)
        full=json.loads(super().generate(stage,legacy))
        if stage=='decide':
            # Exercise changed actions, not just the trivial keep path; one won
            # consumption is feasible for these synthetic initial states.
            if request['month'] % 2 == 0:
                full['action']['consumption_krw']['food']=1
                full['deviation_reason']='합성 1원 변경'
            if self.compact:
                assert 'action' not in request['output_contract']
                b=baseline(request)
                full['action_selection']=encode_action(full.pop('action'),b)
        return json.dumps(full,ensure_ascii=False)

def main():
    socket.socket=no_network;socket.create_connection=no_network
    before=hashes();rows=[]
    for p in sorted(LIVE.glob('*/execution/*.json')):
        rec=read(p);ex=rec['data'];folder=p.parent.parent;m=rec['month'];ns=rec['namespace']
        plan=read(folder/(ex['plan_id']+'.json'))
        req=dict(stage='decide',month=m,context={'active_plan':plan})
        b=baseline(req);a=ex['requested_action'];selection=encode_action(a,b)
        actual=materialize(selection,b);assert actual==a
        opened=read(folder/f'state/m{m:03d}_open.json')['data']
        obs=read(folder/f'event/m{m:03d}_ledger_environment.json')['data']['observed']
        env=envs[ns['household'],ns['condition']]
        left=env.preview(opened,obs,a);right=env.preview(opened,obs,actual)
        assert left==right
        for k in left:assert left[k]==ex[k],(p,k)
        assert left['calculation']['liquid_asset_identity_residual_krw']==0
        rows.append(dict(path=ns['household']+'_'+ns['condition'],month=m,mode=selection['mode'],changes=len(selection['changes']),action_equal=True,full_preview_equal=True,saved_execution_equal=True))
    assert len(rows)==128
    # All allowed paths round-trip together, explicit zero, signed withdrawal,
    # deterministic derived housing, no input mutation.
    a=zero_action();a['consumption_krw']['food']=100;a['cbdc_use_krw']['food']=50
    req=dict(stage='decide',month=2,context={'active_plan':dict(id='plan/test',data={'schedule':{'2':a}})})
    b=baseline(req);frozen=copy.deepcopy(b);target=copy.deepcopy(a)
    target['consumption_krw']['food']=0;target['cbdc_use_krw']['food']=0
    target['deposit_delta_krw']=-100;target['buy_units']=2;target['sell_units']=1
    target['housing_payment_krw']['other_housing']=25;target['consumption_krw']['housing']=25
    sel=encode_action(target,b);assert materialize(sel,b)==target and b==frozen
    keep=encode_action(a,b);assert materialize(keep,b)==a
    bad=[]
    for field,value in [('month',1),('month',True),('baseline_sha256','bad'),('mode','auto'),('changes',None)]:
        x=copy.deepcopy(keep);x[field]=value;bad.append(x)
    for path,value in [('/buy_units',True),('/buy_units',1.5),('/buy_units',-1),('/buy_units',None),('/consumption_krw/housing',5),('/housing_payment_krw/current_rent',5),('/housing_payment_krw/old_rent_arrears',5),('/unknown',0)]:
        x=copy.deepcopy(keep);x.update(mode='patch',changes=[dict(path=path,value=value)]);bad.append(x)
    x=copy.deepcopy(sel);x['changes'].append(x['changes'][0]);bad.append(x)
    x=copy.deepcopy(sel);x['mode']='keep';bad.append(x)
    x=copy.deepcopy(keep);x['mode']='patch';bad.append(x)
    for x in bad:
        try:materialize(x,b)
        except (ValueError,TypeError):pass
        else:raise AssertionError('bad patch accepted')
    # Infeasible financial choice is retained exactly, rejected by economics;
    # the materializer does not rebalance or call it a schema failure.
    env=envs['mini01','D1'];state=env.initial_state();obs=env.observe(state,1);opened=env.open_month(state,1,obs)
    impossible=copy.deepcopy(a);impossible['deposit_delta_krw']=10**15
    resolved=materialize(encode_action(impossible,b),b)
    assert resolved==impossible and not env.preview(opened,obs,resolved)['valid']
    coupled=copy.deepcopy(a);coupled['consumption_krw']['food']=1
    resolved=materialize(encode_action(coupled,b),b)
    assert resolved['cbdc_use_krw']['food']==50 and not env.preview(opened,obs,resolved)['valid']
    print('saved128 previews and boundary cases PASS',flush=True)
    # Two independent real 32-path engine runs with identical synthetic choices.
    with tempfile.TemporaryDirectory() as td:
        left=old.build_paths(Path(td)/'full',lambda ns:SameModel(ns,False))
        right=new.build_paths(Path(td)/'patch',lambda ns:SameModel(ns,True))
        for (name,l,le),(name2,r,re) in zip(left,right):
            assert name==name2
            for m in range(1,5):
                for engine,env in [(l,le),(r,re)]:
                    prev=engine.store.get('state','initial' if m==1 else f'm{m-1:03d}_close')['data']
                    assert engine.step(env.observe(prev,m))['status']=='COMPLETE'
                assert l.store.get('execution',f'm{m:03d}')['data']==r.store.get('execution',f'm{m:03d}')['data']
                assert r.store.get('audit',f'm{m:03d}_a000_action_patch') is not None
                raw=json.loads(r.store.get('response',f'm{m:03d}_a000')['data']['raw_text'])
                assert 'action_selection'in raw and 'action'not in raw
            assert any(x['kind']=='interpretation' for x in r.store.get('request','m004_p000')['data']['context']['sources'])
            print(name+' paired4 PASS',flush=True)
        n=len(calls)
        for _,r,env in right:
            prev=r.store.get('state','m003_close')['data'];r.step(env.observe(prev,4))
        assert len(calls)==n
    assert hashes()==before
    OUT.mkdir(exist_ok=True)
    result=dict(status='PASS_OFFLINE',saved_execution_comparisons=128,paired_engine_paths=32,paired_engine_months=128,negative_patch_cases=len(bad),economic_rejections_preserved=2,reflection_to_month4=True,cache_extra_calls=0,paid_calls=0,network_blocked=True,original_hashes_unchanged=len(before),real_llm_behavior_verified=False,rows=rows)
    (OUT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    (OUT/'preservation.json').write_text(json.dumps(before,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items()if k!='rows'},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
