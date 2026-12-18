import sys,numpy as np,pandas as pd
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
irx=load('^IRX')['close'].ffill()/100
MARK=.044; COST=1.0e-4
def daily(y,entry='close',start='2000-01-01',mode='ibs_hi',thr=.2,maxh=5):
    d=load(y); d=d[d.index>=start]; d=d[d.high>d.low].copy()
    ibs=((d.close-d.low)/(d.high-d.low)).values; C=d.close.values;H=d.high.values;O=d.open.values;n=len(d)
    pos=np.zeros(n)   # position held over close-to-close return ending at day t
    pnl=np.zeros(n); i=0; ntr=0; rows=[]
    idx=d.index
    r=irx.reindex(idx,method='ffill').fillna(.02).values
    nights=np.r_[1,np.diff(idx.values).astype('timedelta64[D]').astype(int)]
    while i<n-2:
        if not ibs[i]<thr: i+=1; continue
        e=i; px=C[i]
        if entry=='open':
            e=i+1; pnl[e]+=C[e]/O[e]-1
            pos_start=e+1
            if not O[e]>0: i+=1; continue
        else: pos_start=e+1
        x=i+1
        while x<min(n-1,i+maxh) and C[x]<=H[x-1]: x+=1
        if entry=='open' and x<e: x=e
        for t in range(pos_start,x+1):
            pnl[t]+=C[t]/C[t-1]-1-(r[t]+MARK)*nights[t]/365
        pnl[e]-=COST; pnl[x]-=COST
        pos[pos_start:x+1]=1
        if entry=='open': pos[e]=1
        rows.append((idx[i],idx[x],np.prod(1+pnl[e:x+1])-1)); ntr+=1
        i=x
    s=pd.Series(pnl,index=idx); p=pd.Series(pos,index=idx); t=pd.DataFrame(rows,columns=['t0','t1','ret']).set_index('t0')
    return s,p,t,d
def bh(d):
    idx=d.index; r=irx.reindex(idx,method='ffill').fillna(.02).values; nights=np.r_[1,np.diff(idx.values).astype('timedelta64[D]').astype(int)]
    return pd.Series(d.close.pct_change().fillna(0).values-(r+MARK)*nights/365,index=idx), d.close.pct_change().fillna(0)
for k,y in (('US500','^GSPC'),('USTEC','^NDX'),('US2000','^RUT'),('US30','^DJI')):
  for entry in ('close','open'):
    s,p,t,d=daily(y,entry)
    print(k,entry,'expo %.0f%% n/yr %.1f'%(p.mean()*100,len(t)/25.8))
    print('   all    ',fmt(stats(s)))
    for a,b in (('2000','2009'),('2010','2019'),('2020','2025-10')):
        print('   ',a,b,fmt(stats(s[a:b])),'worst day %.1f%%'%(s[a:b].min()*100))
    if entry=='close':
        b1,b0=bh(d)
        print('   B&H(cfd swap)',fmt(stats(b1)),'| no-swap',fmt(stats(b0)))
        for a,b in (('2000','2009'),('2010','2019'),('2020','2025-10')):
            print('    B&H',a,b,fmt(stats(b1[a:b])))
# conditional mean of day-return by held vs not held (beta control)
print('beta control: mean daily cc return when in position vs out (bp), and random-entry same-length bootstrap')
rng=np.random.default_rng(3)
for k,y in (('US500','^GSPC'),('USTEC','^NDX'),('US2000','^RUT'),('US30','^DJI')):
    s,p,t,d=daily(y,'close')
    r=d.close.pct_change().fillna(0)
    for a,b in (('2000','2009'),('2010','2019'),('2020','2025-10')):
        rr=r[a:b];pp=p[a:b]
        m1=rr[pp>0].mean()*1e4;m0=rr[pp==0].mean()*1e4
        se=(rr[pp>0].var()/ (pp>0).sum()+rr[pp==0].var()/(pp==0).sum())**.5*1e4
        print(k,a,f"in {m1:6.1f} out {m0:6.1f} diff {m1-m0:6.1f} t {(m1-m0)/se:4.1f} expo {pp.mean()*100:.0f}%")
