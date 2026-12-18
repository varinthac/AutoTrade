import os,sys,numpy as np,pandas as pd,warnings
warnings.filterwarnings('ignore')
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
src=open(r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code\m10.py").read()
exec(src[src.index("irx=load"):src.index("ndx=load('^NDX')")])
ndx=load('^NDX')
btc=load('BTC-USD');c=btc.close;r=c.pct_change().fillna(0)
def trend(n,sw=.20,cost=4e-4):
    pos=(c>c.rolling(n).mean()).astype(float).shift(1).fillna(0); pos[c.rolling(n).mean().shift(1).isna()]=0
    return pos*r-pos*sw/365-pos.diff().abs().fillna(0)*cost,pos
idx=pd.date_range('2015-01-01','2025-10-31',freq='D')
bz,_=trend(100); b=bz.reindex(idx).fillna(0)
print('combos at real lot ratios: A=$3000 (.95x/.26x) B=$3750 (.76x/.21x)')
for X,e in ((.25,'close'),(.25,'open'),(.30,'close'),(.30,'open')):
    a=ibs_book(ndx,X,entry=e)[0].reindex(idx).fillna(0)
    for nm,wa,wb in (('A3000',.95,.26),('B3750',.76,.21)):
        z=a*wa+b*wb; st=stats(z,365)
        z2=z-.5*z.mean(); st2=stats(z2,365)
        print(f"gate {X} {e:5s} {nm}",fmt(st),'worst %.1f%%'%(z.min()*100),'| 50%% mean haircut: CAGR %.1f DD %.1f R/DD %.2f'%(st2['cagr'],st2['maxdd'],st2['calmar']))
rng=np.random.default_rng(11)
def boot(z,yrs=5,bl=30,n=3000):
    v=z.values;N=len(v);T=int(365*yrs);k=T//bl+1
    st=rng.integers(0,N-bl,(n,k)); ix=(st[:,:,None]+np.arange(bl)[None,None,:]).reshape(n,-1)[:,:T]
    p=v[ix]; eq=np.cumprod(1+p,axis=1); dd=1-(eq/np.maximum.accumulate(eq,axis=1)); md=dd.max(axis=1); cg=eq[:,-1]**(1/yrs)-1
    return np.median(cg),np.median(md),(md<=.15).mean(),((md<=.15)&(cg>=.08)).mean(),(cg<0).mean()
print('block bootstrap (30d blocks, 5y paths): median CAGR, median maxDD, P(DD<=15), P(DD<=15 & CAGR>=8), P(CAGR<0)')
a30=ibs_book(ndx,.30)[0].reindex(idx).fillna(0); a25=ibs_book(ndx,.25)[0].reindex(idx).fillna(0)
for nm,z in (('gate.25 B3750',a25*.76+b*.21),('gate.30 B3750',a30*.76+b*.21),('gate.25 A3000',a25*.95+b*.26),('gate.30 A3000',a30*.95+b*.26)):
    for hc in (1,.5,.25):
        zz=z-(1-hc)*z.mean()
        print(nm,f"mean x{hc}",' '.join(f"{v:.3f}" for v in boot(zz)))
print('IBS trade level, gate .30 & .25 close')
def tr(X):
    d=ndx[ndx.index>='2000'];d=d[d.high>d.low]
    C=d.close.values;H=d.high.values;n=len(d);ids=d.index;ibs=((d.close-d.low)/(d.high-d.low)).values;rv=(d.close.pct_change().rolling(20).std()*252**.5).values
    rr=irx.reindex(ids,method='ffill').fillna(.02).values;i=0;o=[]
    while i<n-2:
        if not(ibs[i]<.2 and rv[i]<=X): i+=1;continue
        x=i+1
        while x<min(n-1,i+5) and C[x]<=H[x-1]: x+=1
        nts=(ids[x]-ids[i]).days
        o.append((ids[i],C[x]/C[i]-1-(rr[i]+.044)*nts/365-2e-4,nts,x-i));i=x
    return pd.DataFrame(o,columns=['t','ret','nts','bars']).set_index('t')
for X in (.25,.30):
    t=tr(X);w=t.ret[t.ret>0].sum();l=-t.ret[t.ret<0].sum();ex=t.ret.sort_values(ascending=False).iloc[5:]
    print(X,'n',len(t),'mean bp %.1f sd bp %.0f t %.2f win %.1f%% PF %.2f PF ex-top5 %.2f medianbars %d nights %.1f | n for t=2: %d (%.1f yrs) | 2010+ mean %.1f PF %.2f'%(t.ret.mean()*1e4,t.ret.std()*1e4,t.ret.mean()/t.ret.std()*len(t)**.5,(t.ret>0).mean()*100,w/l,ex[ex>0].sum()/-ex[ex<0].sum(),t.bars.median(),t.nts.mean(),(2*t.ret.std()/t.ret.mean())**2,(2*t.ret.std()/t.ret.mean())**2/(len(t)/25.8),t['2010':].ret.mean()*1e4,t['2010':].ret[t['2010':].ret>0].sum()/-t['2010':].ret[t['2010':].ret<0].sum()))
    print('  worst trades %',(t.ret.sort_values().head(5)*100).round(1).tolist())
t=trend(100)[1]; ch=t.diff().abs()
pz=[];inpos=False
for i,(dt,p) in enumerate(t.items()):
    if p==1 and not inpos: e=c[dt];inpos=True;s=dt
    if p==0 and inpos: pz.append((s,c[dt]/e-1-.20*(dt-s).days/365-8e-4,(dt-s).days));inpos=False
q=pd.DataFrame(pz,columns=['s','ret','days'])
print('BTC SMA100 trades n',len(q),'/yr %.1f'%(len(q)/11.1),'mean %.1f%% median %.1f%% win %.0f%% PF %.2f avg days %.0f; top3 share of sum %.0f%%'%(q.ret.mean()*100,q.ret.median()*100,(q.ret>0).mean()*100,q.ret[q.ret>0].sum()/-q.ret[q.ret<0].sum(),q.days.mean(),q.ret.sort_values().tail(3).sum()/q.ret.sum()*100))
print(' by start year sum ret',q.groupby(q.s.dt.year).ret.sum().round(2).to_dict())
