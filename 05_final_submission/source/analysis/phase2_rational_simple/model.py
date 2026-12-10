"""CRRA finite-horizon optimizer via merging adjacent budget blocks.
No borrowing. Fixed rent is included in consumption, never charged twice.
Monetary solver units are 10,000 KRW. No artificial epsilon consumption.
"""
import numpy as np
from scipy.optimize import brentq

GAMMA=2.0
DELTA=0.9898
ANNUAL_RETURN=0.02

def solve(income,prices,rent,initial_assets,*,gamma=GAMMA,delta=DELTA,annual_return=ANNUAL_RETURN):
 y,p,l=map(lambda v:np.asarray(v,dtype=float),(income,prices,rent))
 if not (y.ndim==p.ndim==l.ndim==1 and len(y)==len(p)==len(l) and len(y)>0):raise ValueError('shape')
 if not all(np.isfinite(v).all()for v in [y,p,l]) or not np.isfinite(initial_assets):raise ValueError('nonfinite')
 if np.any(p<=0) or np.any(l<0) or initial_assets<0 or gamma<=0 or not 0<delta<=1 or annual_return<=-1:raise ValueError('domain')
 R=(1+annual_return)**(1/12);t=np.arange(len(y));discount=R**(-t)
 d=p*discount;q=(delta**t/d)**(1/gamma);floor=l/p
 resources=y*discount;resources[0]+=initial_assets
 budget=np.cumsum(resources);required=np.cumsum(l*discount)
 bad=np.where(budget<required-1e-7)[0]
 if len(bad):
  k=int(bad[0]);return dict(status='INFEASIBLE_FIXED_PAYMENTS',first_month=k+1,discounted_shortfall=float(required[k]-budget[k]),consumption=None)
 def block(start,end,amount):
  dd=d[start:end];qq=q[start:end];ff=floor[start:end];mincost=float(dd@ff)
  if amount<=mincost+1e-10:level=0.0 if amount>=mincost-1e-8 else -float('inf')
  else:
   hi=amount/float(dd@qq)
   level=brentq(lambda z:float(dd@np.maximum(ff,z*qq))-amount,0,hi*(1+1e-12),xtol=1e-12)
  return [start,end,amount,level]
 blocks=[]
 for i,amount in enumerate(resources):
  b=block(i,i+1,float(amount))
  while blocks and blocks[-1][3]>b[3]:
   a=blocks.pop();b=block(a[0],b[1],a[2]+b[2])
  blocks.append(b)
 c=np.empty(len(y))
 for start,end,amount,level in blocks:
  if not np.isfinite(level):raise AssertionError('unresolved infeasible block')
  c[start:end]=np.maximum(floor[start:end],level*q[start:end])
 if np.any(c<=0):return dict(status='ZERO_CONSUMPTION_CRRA_UNDEFINED',first_month=int(np.where(c<=0)[0][0])+1,consumption=None)
 cn=c*p;assets=[];a=float(initial_assets);residual=[];interest=[]
 for yt,ct in zip(y,cn):
  saving=a+yt-ct
  if saving < -1e-6:raise AssertionError('borrowing')
  # Do not round decisions to KRW or clip materially negative balances.
  it=saving*(R-1);close=R*saving
  residual.append(close-a-yt+ct-it);assets.append(close);interest.append(it);a=close
 assert abs(assets[-1])<1e-5
 assert max(abs(x)for x in residual)<1e-6
 # Check Euler equality inside slack blocks and no-borrowing inequality at boundaries.
 mu=(delta**t)*c**(-gamma)/d
 for i in range(len(c)-1):
  if c[i]>floor[i]+1e-6 and c[i+1]>floor[i+1]+1e-6:
   assert mu[i]>=mu[i+1]-1e-7*max(1,mu[i],mu[i+1])
   if assets[i]>1e-5:assert np.isclose(mu[i],mu[i+1],rtol=1e-6,atol=1e-7)
 return dict(status='SOLVED',consumption=cn.tolist(),real_consumption=c.tolist(),assets_end=assets,interest=interest,net_saving_before_interest=(y-cn).tolist(),
             max_accounting_residual=max(abs(x)for x in residual),terminal_assets=assets[-1],blocks=len(blocks),
             gamma=gamma,delta=delta,annual_return=annual_return,horizon=len(y),units='10000_KRW')
