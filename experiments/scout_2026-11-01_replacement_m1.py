# Sharpe -> P(ret/DD) bar translation, Gaussian daily and t(4) fat tail
import numpy as np
rng=np.random.default_rng(7)
def sim(S,sig,yrs,n=4000,df=None):
    T=int(252*yrs); mu=S*sig/252; s=sig/252**.5
    if df: z=rng.standard_t(df,(n,T))/np.sqrt(df/(df-2))
    else: z=rng.standard_normal((n,T))
    eq=np.cumprod(1+mu+s*z,axis=1); peak=np.maximum.accumulate(eq,axis=1); dd=(1-eq/peak).max(axis=1)
    cagr=eq[:,-1]**(1/yrs)-1
    return np.median(dd),np.mean((dd<=.15)),np.mean((dd<=.15)&(cagr>=.08)), np.mean(cagr>=.08)
print("Annual excess target: Sharpe S at vol sig=8%/S, so expected +8%/yr; report median maxDD, P(DD<=15%), P(both)")
for yrs in (5,10):
  for S in (0.5,0.6,0.7,0.8,1.0,1.2,1.5):
    sig=.08/S
    a=sim(S,sig,yrs); b=sim(S,sig,yrs,df=4)
    print(f"{yrs}y S={S:.1f} vol={sig*100:4.1f}% medDD {a[0]*100:5.1f}% P(DD<=15) {a[1]:.2f} P(both) {a[2]:.2f} | t4 medDD {b[0]*100:5.1f}% P(both) {b[2]:.2f}")
print('Fixing DD: vol that gives median maxDD 15%, return it implies')
for S in (0.3,0.5,0.7,1.0):
    for sig in np.arange(.03,.2,.005):
        if sim(S,sig,10,1500)[0]>=.15: print(f"S={S} 10y: vol~{sig*100:.1f}% -> ret ~{S*sig*100:.1f}%/yr"); break
