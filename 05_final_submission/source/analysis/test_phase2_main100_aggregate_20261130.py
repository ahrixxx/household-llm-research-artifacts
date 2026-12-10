"""Network-disabled 100-household aggregation validation; no cognitive model calls."""
import json,socket,tempfile,copy
from pathlib import Path
import phase2_main100_aggregate_20261130 as a
from phase2_integrated_v53.contracts import zero_action
OUT=a.ROOT/'outputs/phase2_main100_aggregate_validation_20261130'
class Memory:
    def __init__(self):self.data={}
    def get(self,k,key):return self.data.get((k,key))
    def keys(self,k):return sorted(key for kind,key in self.data if kind==k)

def fixture(r,c,e):
    s=Memory();s.data['config','run']=dict(engine='phase2_integrated_v53_full_memory',environment=e.contract(),model={'model':'SYNTHETIC_AGGREGATE','network':False})
    state=e.initial_state();s.data['state','initial']=state
    for m in range(1,25):
        key=f'm{m:03d}';obs=e.observe(state,m);opened=e.open_month(state,m,obs);ac=zero_action();ac['consumption_krw']['food']=100
        if c in ['D0','D1']:ac['cbdc_use_krw']['food']=100
        for field,value in [('deposit_delta_krw',1000),('buy_units',1),('sell_units',1),('deposit_delta_krw',-1000)][(m-1)%4:(m-1)%4+1]:
            candidate=copy.deepcopy(ac);candidate[field]=value
            if e.preview(opened,obs,candidate)['valid']:ac=candidate
        ex=e.preview(opened,obs,ac)
        if not ex['valid']:ex=e.preview(opened,obs,zero_action())
        assert ex['valid']
        s.data['state',key+'_open']=opened;s.data['event',key+'_ledger_environment']={'observed':obs};s.data['execution',key]=ex;s.data['state',key+'_close']=ex['closing_state'];s.data['event',key+'_complete']={'status':'COMPLETE'}
        state=ex['closing_state']
    s.data={k:json.loads(json.dumps(v))for k,v in s.data.items()}
    return s

def test():
    socket.socket=lambda *x,**y:(_ for _ in()).throw(AssertionError('NETWORK_FORBIDDEN'))
    rows=a.roster();paths=[];sample=None;hashes={str(p):a.sha(p)for p in [a.ROSTER,a.ROOT/'outputs/phase2_pilot16_live_20261108/budget.json']}
    coverage=dict(deposit=0,buy=0,sell=0,cbdc=0)
    for i,(r,c,e)in enumerate(a.environments(rows)):
        reader=fixture(r,c,e);p=a.read_path(reader,r,c,e,True)
        assert p['status']=='COMPLETE',(r['sample_id'],c,p['technical_error'])
        assert len(p['months'])==p['completed_cycles']==24
        for m in p['months']:
            coverage['deposit']+=bool(m['deposit_in']or m['deposit_out']);coverage['buy']+=bool(m['buy']);coverage['sell']+=bool(m['sell']);coverage['cbdc']+=bool(m['cbdc_consumption'])
        paths.append(p)
        if sample is None:sample=(reader,r,c,e)
        if (i+1)%100==0:print('validated paths',i+1,'/400',flush=True)
    report=a.aggregate(paths)
    assert report['combined']['executed_months']==report['combined']['completed_cycles']==9600
    for name,n in [('batch1',50),('batch2',50),('combined',100)]:
        pairs=report[name]['pairs_by_horizon']['24'];assert len(pairs)==6 and all(x['complete_pairs']==n for x in pairs)
        assert sum(x['mpc']is not None for x in pairs)==3
    reader,r,c,e=sample
    assert a.read_path(Memory(),r,c,e,True)['status']=='NOT_STARTED'
    assert a.read_path(reader,r,c,e,False)['status']=='INVALID'
    broken=copy.deepcopy(reader);del broken.data['execution','m012'];assert a.read_path(broken,r,c,e,True)['status']=='INVALID'
    broken=copy.deepcopy(reader);broken.data['state','m024_close']['cash_krw']+=1;assert a.read_path(broken,r,c,e,True)['status']=='INVALID'
    broken=copy.deepcopy(reader);broken.data['execution','m024']['calculation']['consumption_total_krw']+=1;assert a.read_path(broken,r,c,e,True)['status']=='INVALID'
    partial=copy.deepcopy(reader)
    for kind,key in list(partial.data):
        if key.startswith('m')and int(key[1:4])>12:del partial.data[kind,key]
    partial.data['failure','m013_unknown']={'reason':'test'}
    p=a.read_path(partial,r,c,e,True);assert p['status']=='PARTIAL_WITH_FAILURE'and len(p['months'])==12
    changed=[p if (x['household'],x['condition'])==(p['household'],p['condition'])else x for x in paths]
    q=a.compare(changed,24);assert sum(x['complete_pairs']==99 for x in q)==3 and all(x['months']==12 for x in q[0]['common_observed_period']if x['household']==r['sample_id'])
    incomplete=copy.deepcopy(reader);del incomplete.data['event','m024_complete'];p=a.read_path(incomplete,r,c,e,True);assert p['status']=='EXECUTED_AWAITING_CYCLE'and p['completed_cycles']==23
    failed=Memory();failed.data={k:v for k,v in reader.data.items()if k[0]=='config'or k==('state','initial')};failed.data['failure','m001_unknown']={};assert a.read_path(failed,r,c,e,True)['status']=='FAILED_NO_EXECUTION'
    # Independent arithmetic fixture: ratios [-1,2], mean .5; ratio of sums 1.
    toy=[]
    for h,base,cost,grant in [('a',200,100,100),('b',100,500,200)]:
        for condition in a.CONDITIONS:
            toy.append(dict(household=h,condition=condition,completed_cycles=1,months=[dict(month=1,consumption=base if condition=='B'else cost,real_consumption=base if condition=='B'else cost,payment=0 if condition=='B'else grant,real_payment=0 if condition=='B'else grant)]))
    pair=a.compare(toy,1)[0];assert pair['mpc']['household_ratios']['mean']==.5 and pair['mpc']['aggregate_ratio']==1
    toy[1]['months'][0]['payment']=toy[1]['months'][0]['real_payment']=0;assert a.compare(toy,1)[0]['mpc']['undefined_zero_payment']==1
    # Disk reader checks record envelopes, independently from ledger replay.
    with tempfile.TemporaryDirectory()as td:
        ns={'household':r['sample_id'],'condition':c,'repeat':0};disk=a.Reader(td,ns);p=disk.root/'state/initial.json';p.parent.mkdir(parents=True)
        data=e.initial_state();rec=dict(namespace=ns,id='state/initial',data=data,data_hash=a.digest(data));p.write_text(json.dumps(rec));assert disk.get('state','initial')==data
        rec['data_hash']='bad';p.write_text(json.dumps(rec))
        try:disk.get('state','initial');raise AssertionError('tamper accepted')
        except ValueError:pass
    assert all(a.sha(p)==h for p,h in hashes.items())
    OUT.mkdir(exist_ok=True);result=dict(status='PASS_OFFLINE_AGGREGATION',households=100,paths=400,synthetic_path_months=9600,pairs_per_batch=6,full_pairs_per_comparison=100,coverage=coverage,tests=['input_roster_and_no_overlap','9600_common_ledger_replays','batch1_batch2_combined','six_pairs_and_two_mpc','missing_not_zero','gap_rejected','state_and_ledger_tamper_rejected','cycle_vs_execution','partial_failure_common_period','synthetic_excluded_by_default','negative_and_above_one_mpc','zero_denominator_undefined','record_hash_rejected','original_roster_budget_unchanged'],paid_calls=0,cognitive_calls=0,real_behavior_certified=False)
    (OUT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':test()
