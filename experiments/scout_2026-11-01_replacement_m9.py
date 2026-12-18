import os,sys,numpy as np,pandas as pd,warnings,json
warnings.filterwarnings('ignore')
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
irx=load('^IRX')['close'].ffill()/100
src=open(r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code\m5.py").read()
exec(src[src.index('def book'):src.index('print("(a)')])
csv=pd.read_csv(r"D:\ForexTrade\reports\exp118_swap_ICMarketsSC-Demo_20260905.csv")
print(csv[csv.group.str.startswith('Crypto')][['symbol','volume_min','contract','swap_mode','swap_long_raw','swap_short_raw','triple_day','price','spread_price','trade_mode']].head(20).to_string())
print('--- IC-quoted cur prices (Yahoo meta, not simulated):')
for y in ('^NDX','^GSPC','^DJI','^N225','^FTSE','^GDAXI','^AXJO','^HSI','^FCHI','SI=F','CL=F','BTC-USD'):
    j=json.load(open(os.path.join(YD,y.replace('^','_').replace('=','-')+'.json')))['chart']['result'][0]['meta']
    print(y,j.get('regularMarketPrice'),j.get('currency'))
d=pd.read_json if False else None
b=load('BTC-USD',end='2025-10-31') if False else None
import lib
lib.GOLDY=lib.GOLDY
btc=load('BTC-USD'); c=btc.close
print('BTC',c.index[0],c.index[-1])
r=c.pct_change().fillna(0)
for sw in (.0588,.20):
  for n in (50,100,200):
    pos=(c>c.rolling(n).mean()).astype(float).shift(1).fillna(0)
    net=pos*(r-sw/365)-pos.diff().abs().fillna(0)*4e-4
    for f in (1,.2):
        z=net*f
        if f==.2 or n==100:
            print(f"swap {sw*100:.1f}% SMA{n} f={f}",fmt(stats(z,365)),'|2021+ Sh %.2f DD %.1f'%(stats(z['2021':],365)['sharpe'],stats(z['2021':],365)['maxdd']),'|2022-10+ Sh %.2f'%stats(z['2022-10':],365)['sharpe'],'switch/yr %.1f'%(pos.diff().abs().sum()/11.1))
print('--- IBS implementation (USTEC 0.1 lot on/off, cost 1bp/side, r+4.4% swap, constant notional ratio)')
ndx=load('^NDX');spx=load('^GSPC')
s,p,n=book(ndx)
for a,e in (('2000','2025-10'),('2010','2025-10'),('2000','2009')):
    x=s[a:e]
    print(a,e,'daily<-2%%: %.1f/yr, <-3%%: %.1f/yr, worst %.1f%%; best %.1f%%; pos months %.0f%%; pos years %s'%((x<-.02).sum()/(len(x)/252),(x<-.03).sum()/(len(x)/252),x.min()*100,x.max()*100,((1+x).resample('ME').prod()>1).mean()*100,((1+x).resample('YE').prod()>1).sum()),len(x)//252)
yr=(1+s).resample('YE').prod()-1
print('USTEC 1x by year:',' '.join(f"{i.year%100:02d}:{v*100:+.0f}" for i,v in yr.items()))
yr2=(1+book(spx)[0]).resample('YE').prod()-1
print('US500 1x by year:',' '.join(f"{i.year%100:02d}:{v*100:+.0f}" for i,v in yr2.items()))
def nonc(x,scale):
    # arithmetic: fixed notional = scale*E0, no compounding
    e=1+(x*scale).cumsum(); dd=(e-e.cummax()).min(); return (x*scale).mean()*252, dd
for eq,lot in ((3000,2949),(3750,2949)):
    sc=lot/eq
    for a in ('2000','2010'):
        m,dd=nonc(s[a:'2025-10'],sc); print(f"eq ${eq} USTEC 0.1lot scale {sc:.2f} from {a}: mean {m*100:.1f}%/yr ${m*eq:.0f}/yr, fixed-$ maxDD {dd*100:.1f}% ${dd*eq:.0f}, ratio {m/abs(dd):.2f}")
# vol-skip on/off variants (one comparison each): skip entry if 20d rv>X
for X in (.25,.30,.40):
    d=ndx[ndx.index>='2000']; 
    z,pp,nn=book(d,sizer=None)
    # emulate: run with gate
    rv=d.close.pct_change().rolling(20).std()*252**.5
    # re-run manual: use book with hack gate via masking ibs by setting low to high? simple approach: copy of book with rv cap
    C=d.close.values;H=d.high.values;L=d.low.values;idx=d.index;n2=len(d);ibs=((d.close-d.low)/(d.high-d.low)).values
    r=irx.reindex(idx,method='ffill').fillna(.02).values;nt=np.r_[1,np.diff(idx.values).astype('timedelta64[D]').astype(int)]
    pnl=np.zeros(n2);i=0;cnt=0;rvv=rv.values
    while i<n2-2:
        if not(ibs[i]<.2) or not(rvv[i]<=X): i+=1;continue
        x=i+1
        while x<min(n2-1,i+5) and C[x]<=H[x-1]: x+=1
        for t in range(i+1,x+1): pnl[t]+=C[t]/C[t-1]-1-(r[t]+.044)*nt[t]/365
        pnl[i]-=1e-4;pnl[x]-=1e-4;cnt+=1;i=x
    z=pd.Series(pnl,index=idx)
    print(f"skip if rv>{X}: ",fmt(stats(z)),'| 2010+',fmt(stats(z['2010':])),'n/y %.0f'%(cnt/25.8))
print('--- pooled in-vs-out t (timing evidence), 2000-2025-10')
for k,dd in (('US500',spx),('USTEC',ndx),('US2000',load('^RUT')),('US30',load('^DJI'))):
    s0,p0,_=book(dd); rr=dd.close.pct_change().reindex(p0.index).fillna(0)
    a=rr[p0>0];b=rr[p0==0]; se=(a.var()/len(a)+b.var()/len(b))**.5
    print(k,f"in {a.mean()*1e4:.1f} out {b.mean()*1e4:.1f} diff {(a.mean()-b.mean())*1e4:.1f}bp t {(a.mean()-b.mean())/se:.2f} share of total drift earned in-pos {a.sum()/rr.sum()*100:.0f}%")
print('--- 4-US-index equal blend at 1x total')
books=[book(load(y))[0] for y in ('^GSPC','^NDX','^DJI','^RUT')]
bl=pd.concat(books,axis=1).dropna().mean(axis=1); print('blend',fmt(stats(bl)),'|2010+',fmt(stats(bl['2010':])))
bl2=pd.concat(books[:2],axis=1).dropna().mean(axis=1); print('SPX+NDX',fmt(stats(bl2)),'|2010+',fmt(stats(bl2['2010':])))
