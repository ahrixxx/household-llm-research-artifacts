"""Preserve existing explanation diagnostics, replace only the numeric equation checker."""
from phase2_v36_asset_basis_20261120 import explanation_review as previous_review
from .arithmetic import scan

def explanation_review(answer,request):
    result=previous_review(answer,request)
    equations=[];skipped=[]
    def visit(value,path):
        if isinstance(value,str):
            check=scan(value)
            equations.extend(dict(row,answer_path=path)for row in check['equations'])
            skipped.extend(dict(row,answer_path=path)for row in check['skipped_candidates'])
        elif isinstance(value,dict):
            for k,v in value.items():visit(v,path+'/'+str(k))
        elif isinstance(value,list):
            for i,v in enumerate(value):visit(v,path+'/'+str(i))
    visit(answer,'')
    result['explicit_equations']=dict(checked_equations=len(equations),mismatches=sum(not r['matches']for r in equations),equations=equations,skipped_candidates=skipped,coverage=scan('')['coverage'],prose_fully_verified=False,checker='v38_complete_expression')
    return result
