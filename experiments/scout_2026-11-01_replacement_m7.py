import sys,numpy as np,pandas as pd,warnings
warnings.filterwarnings('ignore')
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
irx=load('^IRX')['close'].ffill()/100
src=open(r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code\m5.py").read()
exec(src[src.index('def book'):src.index('print("(a)')])
ndx=load('^NDX'); spx=load('^GSPC')
def fin_series(idx,mark=.044,side=1):
    r=irx.reindex(idx,method='ffill').fillna(.02).values
    nights=np.r_[1,np.diff(idx.values).astype('timedelta64[D]').astype(int)]
    return pd.Series(((r+mark) if side>0 else (mark-r))*nights/365,index=idx)
# alpha vs B&H (CFD-financed) on same notional
print('(1) alpha regression of IBS sleeve on B&H excess (no-swap B&H minus r), daily, Newey-free OLS')
for k,d in (('US500',spx),('USTEC',ndx)):
    s,p,n=book(d)
    b=d.close.pct_change().reindex(s.index).fillna(0)-irx.reindex(s.index,method='ffill').fillna(.02)/252
    for a,e in (('2000','2025-10'),('2000','2009'),('2010','2019'),('2020','2025-10')):
        y=s[a:e];x=b[a:e]; beta=np.cov(x,y)[0,1]/x.var(); res=y-beta*x; al=res.mean()*252; t=res.mean()/res.std()*len(res)**.5
        print(k,a,e,f"beta {beta:.2f} alpha {al*100:5.1f}%/yr t {t:.2f} (sleeve mean {y.mean()*252*100:.1f}%/yr)")
print('(2) next-day return split overnight vs intraday after IBS<.2 vs rest, bp')
for k,d in (('US500',spx),('USTEC',ndx)):
    d2=d[d.index>='2000'].copy(); d2=d2[d2.high>d2.low]
    ibs=(d2.close-d2.low)/(d2.high-d2.low); on=(d2.open/d2.close.shift(1)-1); id_=(d2.close/d2.open-1); lo=ibs.shift(1)<.2
    for a,e in (('2000','2009'),('2010','2019'),('2020','2025-10')):
        l=lo[a:e];print(k,a,f"low-IBS next overnight {on[a:e][l].mean()*1e4:5.1f} intraday {id_[a:e][l].mean()*1e4:5.1f} | else overnight {on[a:e][~l].mean()*1e4:5.1f} intraday {id_[a:e][~l].mean()*1e4:5.1f} n={l.sum()}")
print('(3) TOM long: close of T-2 (2nd last td) -> close T+3 ; net of swap')
for k,d in (('US500',spx),('USTEC',ndx)):
    d2=d[d.index>='2000'].copy(); idx=d2.index
    m=pd.Series(idx.to_period('M'),index=idx); first=(m!=m.shift(1)).values
    pos=np.zeros(len(idx))
    fi=np.where(first)[0]
    for f in fi:
        # returns on last td (f-1) and first 3 tds f,f+1,f+2 (hold 4 sessions)
        a=max(f-1,0); b=min(f+3,len(idx)); pos[a:b]=1
    pos=pd.Series(pos,index=idx)
    r=d2.close.pct_change().fillna(0); fs=fin_series(idx)
    tc=pos.diff().abs().fillna(0)*1e-4
    s=pos*(r-fs)-tc
    print(k,fmt(stats(s)),'expo %.0f%%'%(pos.mean()*100))
    for a,e in (('2000','2009'),('2010','2019'),('2020','2025-10')):
        print('  ',a,fmt(stats(s[a:e])),f"in {r[a:e][pos[a:e]>0].mean()*1e4:.1f} out {r[a:e][pos[a:e]==0].mean()*1e4:.1f}")
    sl,pl,_=book(d)
    x=pd.concat([s,sl],axis=1).dropna(); print('  corr with IBS sleeve',round(x.corr().iloc[0,1],2),'overlap of held days',round(((pos>0)&(pl.reindex(pos.index).fillna(0)>0)).sum()/(pos>0).sum(),2))
    u=(pos.reindex(sl.index).fillna(0)>0)|(pl>0)
    un=pd.Series(np.where(u,1.0,0.0),index=sl.index); 
print('(4) short vol via ETPs (not at IC unless noted)')
sv=load('SVXY'); vx=load('VXX')
print(' SVXY avail',sv.index[0],sv.index[-1],' VXX',vx.index[0])
r=sv.adj.pct_change().dropna()
print(' SVXY raw',fmt(stats(r)),'worst day %.1f%%'%(r.min()*100))
for a,e in (('2011','2017'),('2018-03','2025-10')):
    print('  ',a,e,fmt(stats(r[a:e])))
# scaled: post-2018 SVXY is -0.5x => -1x approx 2*r ; pre 2018 r
r1=pd.concat([r[:'2018-02-27'],r['2018-02-28':]*2])
for f in (.1,.15,.25):
    print(f' f={f} of equity in -1x short front VIX',fmt(stats(r1*f)),'worst day %.1f%%'%((r1*f).min()*100))
print('(5) short UNG CFD: notional fraction f rebalanced daily, fin = short swap r-2.45% credit')
u=load('UNG'); ur=u.adj.pct_change().dropna()
print(' UNG long',fmt(stats(ur)))
fs=fin_series(ur.index,.0245,-1)
for f in (.15,.25,.4):
    z=-ur*f-fs*f-(ur.abs()*f*0)  # no rebalance cost
    print(f' short f={f}',fmt(stats(z)),'worst day %.1f%%'%(z.min()*100),'2010+',fmt(stats(z['2010':])))
    for a,e in (('2007','2012'),('2013','2017'),('2018','2021'),('2022','2025-10')):
        print('    ',a,fmt(stats(z[a:e])))
sl,pl,_=book(ndx)
z=-ur*.25
print(' corr short-UNG vs IBS USTEC',round(pd.concat([z,sl],axis=1).dropna().corr().iloc[0,1],3))
