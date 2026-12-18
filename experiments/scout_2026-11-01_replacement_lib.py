import json,os,glob
import numpy as np,pandas as pd
YD=r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\ydata"
GOLDY={'GLD','IAU','GC=F','GDX'}
def load(sym,end=None):
    fn=os.path.join(YD,sym.replace('^','_').replace('=','-')+'.json')
    j=json.load(open(fn))['chart']['result'][0]
    t=pd.to_datetime(j['timestamp'],unit='s').normalize()
    q=j['indicators']['quote'][0]
    d=pd.DataFrame({k:q[k] for k in ('open','high','low','close')},index=t)
    adj=j['indicators'].get('adjclose')
    d['adj']=adj[0]['adjclose'] if adj else d['close']
    d=d[~d.index.duplicated(keep='last')].dropna(subset=['close'])
    # HOLDOUT ENFORCEMENT: gold-linked stops 2024-07-21; everything else stops 2025-10-31
    hard=pd.Timestamp('2024-07-21') if sym in GOLDY else pd.Timestamp('2025-10-31')
    if end is not None: hard=min(hard,pd.Timestamp(end))
    return d[d.index<=hard]
def stats(r,ppy=252):
    r=r.dropna()
    eq=(1+r).cumprod(); y=len(r)/ppy
    cagr=eq.iloc[-1]**(1/y)-1; vol=r.std()*ppy**.5; sh=r.mean()*ppy/vol if vol>0 else np.nan
    dd=(eq/eq.cummax()-1).min()
    return dict(cagr=cagr*100,vol=vol*100,sharpe=sh,maxdd=dd*100,calmar=cagr/abs(dd) if dd<0 else np.nan,yrs=y)
def fmt(s): return f"CAGR {s['cagr']:6.2f}% vol {s['vol']:5.1f}% Sh {s['sharpe']:5.2f} maxDD {s['maxdd']:7.1f}% R/DD {s['calmar']:5.2f} ({s['yrs']:.1f}y)"
