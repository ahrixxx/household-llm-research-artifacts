"""Resume missing median checkpoints with same objective, verified IPM solver."""
import json,fcntl,time
import prepare_b839_nested_20261027 as n
assert json.loads((n.OUT/'median_solver_diagnostic_20261029.json').read_text())['same_objective_verified']
old=n.ext.pipeline
def pipeline(name,param):
 m=old(name,param)
 if name=='median_l1':m.set_params(model__estimator__solver='highs-ipm',model__estimator__solver_options={'time_limit':300})
 return m
n.ext.pipeline=pipeline
with (n.OUT/'median_l1.fit.lock').open('a') as f:
 fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
 before={str(p.relative_to(n.OUT)):n.sha(p) for p in (n.OUT/'median_l1').iterdir() if p.is_file()}
 n.fit('median_l1')
 assert all(n.sha(n.OUT/p)==h for p,h in before.items())
 n.save(n.OUT/'median_ipm_completion_audit_20261029.json',{'existing_files_unchanged':True,'preserved_hashes':before,'solver':'highs-ipm','purpose':'numerical solver stall repair; same objective, grid, splits, seed, inputs','finished_at':time.time()})
