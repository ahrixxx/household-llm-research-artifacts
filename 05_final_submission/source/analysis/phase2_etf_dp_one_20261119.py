"""One-household numerical integration prototype. Not a population launcher.

Continuous wealth/portfolio grids, integer actual-ledger replay. A periodic
stationary risky continuation avoids a forced sale or zero-value month24 end.
Only full-payment C with positive announced net income is currently supported.
"""
import math
import numpy as np
from phase2_rational_simple.model import DELTA
from phase2_rational_simple.terminal_value_v1 import stationary_crra


class OneHouseholdDP:
    def __init__(self,information,net_income,rent,initial_wealth,nw=31,nq=5,nx=5):
        self.info=information
        self.y=np.asarray(net_income,dtype=float)/10000
        self.rent=np.asarray(rent,dtype=float)/10000
        if len(self.y)!=24 or np.any(self.y<=self.rent) or np.any(self.rent<0):
            raise ValueError('POSITIVE_FULL_PAYMENT_C_DOMAIN_ONLY')
        self.w=np.linspace(0,1,nw)**2*max(initial_wealth/10000+self.y.sum(),self.y[-1]*120)
        self.q=np.linspace(0,1,nq)**2*self.w[-1]*information.data['quarterly_distribution_yield']*1.25
        self.x=np.linspace(0,1,nx)
        self.frac=np.linspace(.04,1.,17)
        self.income_ratios=np.array([.5,.75,.9,1.,1.1,1.25,1.5,2.,3.])
        self.gross,self.weights=information.quadrature(5)
        self.grid=dict(wealth_points=nw,rights_points=nq,portfolio_points=nx,
                       consumption_candidates=len(self.frac)+len(self.income_ratios),
                       quadrature_nodes=5,wealth_max_krw=float(self.w[-1]*10000),
                       upper_boundary='linear marginal extrapolation; not certified convergence')

    def axes(self,phase):
        return self.w, self.q if phase in self.info.data['expected_cash_payment_months'] else np.array([0.])

    def state_grid(self,phase):
        w,q=np.meshgrid(*self.axes(phase),indexing='ij')
        return w.ravel(),q.ravel(),w.shape

    def interp(self,v,phase,w,q):
        wa,qa=self.axes(phase)
        i=np.clip(np.searchsorted(wa,w,side='right')-1,0,len(wa)-2)
        f=(w-wa[i])/(wa[i+1]-wa[i])
        if len(qa)==1:return v[i,0]*(1-f)+v[i+1,0]*f
        j=np.clip(np.searchsorted(qa,q,side='right')-1,0,len(qa)-2)
        h=(q-qa[j])/(qa[j+1]-qa[j])
        return (v[i,j]*(1-f)+v[i+1,j]*f)*(1-h)+(v[i,j+1]*(1-f)+v[i+1,j+1]*f)*h

    def evaluate(self,next_v,phase,w,q,net,rent,price):
        available=np.asarray(w)+net
        c=np.concatenate([available[:,None]*self.frac, np.broadcast_to(net*self.income_ratios,(len(w),len(self.income_ratios)))],axis=1)
        c=np.maximum(rent+1e-6,np.minimum(c,available[:,None]))
        b=available[:,None]-c
        risky=b[:,:,None,None]*self.x[None,None,:,None]
        safe=b[:,:,None,None]*(1-self.x[None,None,:,None])
        nxt,right=self.info.transition(safe,risky,np.asarray(q)[:,None,None,None],phase,self.gross[None,None,None,:])
        vnext=self.interp(next_v,phase%12+1,nxt,right)
        ev=np.sum(vnext*self.weights,axis=-1)
        score=-price/c[:,:,None]+DELTA*ev
        score=np.where(c[:,:,None]>0,score,-np.inf)
        best=np.argmax(score.reshape(len(w),-1),axis=1)
        ci,xi=best//len(self.x),best%len(self.x)
        row=np.arange(len(w))
        return score[row,ci,xi],c[row,ci],self.x[xi]

    def solve(self,tolerance=1e-6,max_iterations=700):
        # Safe solution initializes iteration only. It is not used as a fixed
        # risky terminal value; all phases are updated with risky Bellman steps.
        vals={}
        for phase in range(1,13):
            w,q,shape=self.state_grid(phase)
            vals[phase]=np.array([stationary_crra((a+b)*10000,self.y[-1]*10000)['value'] for a,b in zip(w,q)]).reshape(shape)
        price=114.18/111.59
        for it in range(1,max_iterations+1):
            new={};residual=0.
            for phase in range(1,13):
                w,q,shape=self.state_grid(phase)
                v,_,_=self.evaluate(vals[phase%12+1],phase,w,q,self.y[-1],self.rent[-1],price)
                new[phase]=v.reshape(shape)
                residual=max(residual,float(np.max(np.abs(new[phase]-vals[phase]))))
            vals=new
            if residual<tolerance:break
        self.terminal=vals
        self.terminal_audit=dict(iterations=it,residual=residual,tolerance=tolerance,
            fixed_point_iteration_passed=residual<tolerance,
            certified_error_bound=False,reason='Grid/extrapolation and action discretization require independent refinement; residual is not global optimality.')
        self.values={25:vals[1]}
        for month in range(24,0,-1):
            phase=(month-1)%12+1;w,q,shape=self.state_grid(phase)
            v,_,_=self.evaluate(self.values[month+1],phase,w,q,self.y[month-1],self.rent[month-1],1. if month<=12 else price)
            self.values[month]=v.reshape(shape)
        return self.terminal_audit

    def choose(self,month,liquid_wealth_krw,pending_right_krw):
        if not hasattr(self,'values'):raise ValueError('SOLVE_FIRST')
        if liquid_wealth_krw<0 or pending_right_krw<0:raise ValueError('NONNEGATIVE_STATES')
        if liquid_wealth_krw/10000>self.w[-1] or pending_right_krw/10000>self.q[-1]:raise ValueError('ACTUAL_PATH_OUTSIDE_GRID')
        phase=(month-1)%12+1
        value,c,x=self.evaluate(self.values[month+1],phase,np.array([liquid_wealth_krw/10000]),np.array([pending_right_krw/10000]),self.y[month-1],self.rent[month-1],1. if month<=12 else 114.18/111.59)
        return dict(consumption_krw=float(c[0]*10000),risky_share=float(x[0]),value=float(value[0]),
                    information_sha256=self.info.hashes,diagnostic_grid_policy=True)
