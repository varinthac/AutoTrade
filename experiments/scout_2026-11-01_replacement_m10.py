import os,sys,numpy as np,pandas as pd,warnings
warnings.filterwarnings('ignore')
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
irx=load('^IRX')['close'].ffill()/100
def ibs_book(d,X=None,thr=.2,maxh=5,mark=.044,cost=1e-4,entry='close',start='2000-01-01'):
    d=d[d.index>=start]; d=d[d.high>d.low].copy()
    C=d.close.values;H=d.high.values;O=d.open.values;n=len(d);idx=d.index
    ibs=((d.close-d.low)/(d.high-d.low)).values
    rv=(d.close.pct_change().rolling(20).std()*252**.5).values
    r=irx.reindex(idx,method='ffill').fillna(.02).values;nt=np.r_[1,np.diff(idx.values).astype('timedelta64[D]').astype(int)]
    pnl=np.zeros(n);pos=np.zeros(n);i=0;c=0
    while i<n-2:
        ok=ibs[i]<thr and (X is None or rv[i]<=X)
        if not ok: i+=1;continue
        x=i+1
        while x<min(n-1,i+maxh) and C[x]<=H[x-1]: x+=1
        st=i+1
        if entry=='open':
            pnl[i+1]+=C[i+1]/O[i+1]-1-(0); pnl[i+1]-=cost; st=i+2
        else: pnl[i]-=cost
        for t in range(st,x+1): pnl[t]+=C[t]/C[t-1]-1-(r[t]+mark)*nt[t]/365
        pnl[x]-=cost;pos[i+1:x+1]=1;c+=1;i=x
    return pd.Series(pnl,index=idx),pd.Series(pos,index=idx),c
ndx=load('^NDX');spx=load('^GSPC')
print('gate plateau USTEC / US500, entry close & next open; periods');
for k,d in (('USTEC',ndx),('US500',spx)):
  for X in (None,.20,.25,.30,.35,.40):
    for e in ('close','open'):
        s,p,n=ibs_book(d,X,entry=e)
        print(k,X,e,fmt(stats(s)),'expo %.0f%% n/y %.0f'%(p.mean()*100,n/25.8),'|00-09 Sh %.2f DD %.0f |10-19 Sh %.2f DD %.0f |20-25 Sh %.2f DD %.0f'%tuple(v for a,b in (('2000','2009'),('2010','2019'),('2020','2025-10')) for v in (stats(s[a:b])['sharpe'],stats(s[a:b])['maxdd'])))
s,p,n=ibs_book(ndx,.30)
yr=(1+s).resample('YE').prod()-1
print('USTEC gated .30 by year:',' '.join(f"{i.year%100:02d}:{v*100:+.0f}" for i,v in yr.items()))
print('--- BTC plateau (swap -20%, 4bp oneway), long/flat and long/short')
btc=load('BTC-USD');c=btc.close;r=c.pct_change().fillna(0)
def trend(n,sw=.20,short=False,f=1.,c=c,r=r,cost=4e-4):
    sig=(c>c.rolling(n).mean()).astype(float)
    pos=sig if not short else 2*sig-1
    pos=pos.shift(1).fillna(0); pos[c.rolling(n).mean().shift(1).isna()]=0
    fin=pos.clip(lower=0)*sw/365
    return (pos*r-fin-pos.diff().abs().fillna(0)*cost)*f,pos
for n in (20,50,100,150,200):
    z,pos=trend(n);zs,_=trend(n,short=True)
    print(n,'L/F',fmt(stats(z*.2,365)),'expo %.0f%%'%(pos.mean()*100),'| L/S Sh %.2f'%stats(zs*.2,365)['sharpe'],'| Sh by era',' '.join(f"{stats(z[a:b],365)['sharpe']:+.2f}" for a,b in (('2015','2017'),('2018','2020'),('2021','2023'),('2024','2025-10'))))
bh=r-.20/365; print('BTC B&H w/ swap f=.2',fmt(stats(bh*.2,365)),'no swap',fmt(stats(r*.2,365)))
eth=load('ETH-USD');ce=eth.close;re=ce.pct_change().fillna(0)
for n in (50,100,200):
    z,pos=trend(n,c=ce,r=re); print('ETH',n,fmt(stats(z*.2,365)))
print('--- COMBO USTEC IBS gate .30 + BTC SMA100 L/F, 2015-2025-10')
s0,_,_=ibs_book(ndx,.30); bz,bpos=trend(100)
idx=pd.date_range('2015-01-01','2025-10-31',freq='D')
a=s0.reindex(idx).fillna(0); b=bz.reindex(idx).fillna(0)
print('corr daily',round(a.corr(b),3),'weekly',round(a.resample('W').sum().corr(b.resample('W').sum()),3))
for wa,wb in ((1,0),(0,.2),(.95,.26),(.76,.21),(.7,.2),(.5,.2),(.5,.26)):
    z=a*wa+b*wb; st=stats(z,365); 
    print(f"USTEC {wa:.2f}x + BTC {wb:.2f}x",fmt(st),'worst day %.1f%% | 2015-19 Sh %.2f DD %.0f | 2020-25 Sh %.2f DD %.0f'%(z.min()*100,stats(z['2015':'2019'],365)['sharpe'],stats(z['2015':'2019'],365)['maxdd'],stats(z['2020':],365)['sharpe'],stats(z['2020':],365)['maxdd']),'days<-2%%/yr %.1f'%((z<-.02).sum()/10.8))
z=a*.95+b*.26
y=(1+z).resample('YE').prod()-1; print(' yearly .95/.26',' '.join(f"{i.year%100:02d}:{v*100:+.0f}" for i,v in y.items()))
z=a*.76+b*.21
y=(1+z).resample('YE').prod()-1; print(' yearly .76/.21',' '.join(f"{i.year%100:02d}:{v*100:+.0f}" for i,v in y.items()))
