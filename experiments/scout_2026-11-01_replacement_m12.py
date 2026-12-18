import os,sys,numpy as np,pandas as pd,warnings
warnings.filterwarnings('ignore')
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
src=open(r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code\m10.py").read()
exec(src[src.index("irx=load"):src.index("ndx=load('^NDX')")])
ndx=load('^NDX')
rng=np.random.default_rng(5)
def boot(z,yrs=5,bl=30,n=3000,ppy=252):
    v=z.values;N=len(v);T=int(ppy*yrs);k=T//bl+1
    st=rng.integers(0,N-bl,(n,k)); ix=(st[:,:,None]+np.arange(bl)[None,None,:]).reshape(n,-1)[:,:T]
    eq=np.cumprod(1+v[ix],axis=1); md=(1-eq/np.maximum.accumulate(eq,axis=1)).max(axis=1); cg=eq[:,-1]**(1/yrs)-1
    return np.median(cg),np.median(md),((md<=.15)&(cg>=.08)).mean(),(cg<0).mean()
print('USTEC-only, 2000-2025-10, compounded at ratio; then bootstrap median CAGR,medDD,P(pass),P(loss)')
for X in (.25,.30):
    a=ibs_book(ndx,X)[0]
    for nm,w in (('$3000 .95x',.95),('$3750 .76x',.76)):
        z=a*w; s=stats(z)
        print(X,nm,fmt(s),'| x1',' '.join(f"{v:.3f}" for v in boot(z)),'| x.5',' '.join(f"{v:.3f}" for v in boot(z-.5*z.mean())))
print('CFD-native H1 gated')
P=r"D:\ForexTrade\data\processed"
d=pd.read_parquet(rf"{P}\USTEC_H1.parquet");d['time_utc']=pd.to_datetime(d['time_utc']);d=d.set_index('time_utc').sort_index()
if getattr(d.index,'tz',None) is not None: d.index=d.index.tz_localize(None)
x=d[d.index<='2025-10-31'];ny=x.index.tz_localize('UTC').tz_convert('America/New_York').tz_localize(None);x=x.assign(ny=ny);x=x[(x.ny.dt.hour>=9)&(x.ny.dt.hour<16)];x['day']=x.ny.dt.normalize()
g=x.groupby('day').agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),n=('close','size'));g=g[g.n>=6].drop(columns='n')
for X in (None,.25,.30):
    z,p,n=ibs_book(g,X,start='2010-11-01');print(X,fmt(stats(z)),'n/y %.0f'%(n/stats(z)['yrs']),' '.join(f"{a}:{stats(z[a:b])['sharpe']:+.2f}" for a,b in (('2011','2014'),('2015','2019'),('2020','2022'),('2023','2025-10'))))
