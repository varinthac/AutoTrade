import sys,numpy as np,pandas as pd
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
irx=load('^IRX')['close'].ffill()/100
def book(d,thr=.2,maxh=5,mark=.044,cost=1e-4,gate=None,side=1,start='2000-01-01',exitrule='hi',sizer=None):
    d=d[d.index>=start]; d=d[d.high>d.low].copy()
    ibs=((d.close-d.low)/(d.high-d.low)).values; C=d.close.values;H=d.high.values;L=d.low.values;n=len(d);idx=d.index
    r=irx.reindex(idx,method='ffill').fillna(.02).values
    nights=np.r_[1,np.diff(idx.values).astype('timedelta64[D]').astype(int)]
    sma=pd.Series(C).rolling(200).mean().values
    rv=pd.Series(C).pct_change().rolling(20).std().values*252**.5
    pnl=np.zeros(n);pos=np.zeros(n);i=0;nt=0
    while i<n-2:
        sig=(ibs[i]<thr) if side>0 else (ibs[i]>1-thr)
        if gate=='sma' and not C[i]>sma[i]: sig=False
        if not sig: i+=1; continue
        sz=1.0
        if sizer: 
            if np.isnan(rv[i]): i+=1; continue
            sz=min(sizer/rv[i],1.5)
        x=i+1
        if exitrule=='hi':
            if side>0:
                while x<min(n-1,i+maxh) and C[x]<=H[x-1]: x+=1
            else:
                while x<min(n-1,i+maxh) and C[x]>=L[x-1]: x+=1
        for t in range(i+1,x+1):
            fin=(r[t]+mark) if side>0 else (mark-r[t])
            pnl[t]+=sz*(side*(C[t]/C[t-1]-1)-fin*nights[t]/365)
        pnl[i]-=cost*sz;pnl[x]-=cost*sz;pos[i+1:x+1]=sz;nt+=1;i=x
    return pd.Series(pnl,index=idx),pd.Series(pos,index=idx),nt
print("(a) plateau: full-sample Sharpe 2000-2025-10 / 2010+ net, entry at close")
for k,y in (('US500','^GSPC'),('USTEC','^NDX')):
    d=load(y); rows=[]
    for thr in (.1,.15,.2,.25,.3,.4):
        for mh in (2,3,5,7,10):
            s,p,n=book(d,thr,mh); rows.append((thr,mh,stats(s)['sharpe'],stats(s['2010':])['sharpe']))
    x=pd.DataFrame(rows,columns=['thr','maxh','sh','sh10'])
    print(k,'ALL\n',x.pivot(index='thr',columns='maxh',values='sh').round(2).to_string()); print(k,'2010+\n',x.pivot(index='thr',columns='maxh',values='sh10').round(2).to_string())
print("(b) gates/sizing, thr .2 maxh 5")
for k,y in (('US500','^GSPC'),('USTEC','^NDX'),('US30','^DJI')):
    d=load(y)
    for nm,kw in (('none',{}),('sma200',{'gate':'sma'}),('volsize15',{'sizer':.15}),('sma+vol',{'gate':'sma','sizer':.15})):
        s,p,n=book(d,**kw)
        print(k,f"{nm:10s}",fmt(stats(s)),'expo %.0f%% avgsz %.2f'%((p>0).mean()*100,p[p>0].mean()),'| 2010+',fmt(stats(s['2010':])))
print("(c) other assets: both sides, thr .2, entry close, mark per asset, up to end-of-data allowed")
for nm,y,m,c in (('SPY','SPY',.0245,2e-4),('QQQ','QQQ',.0245,2e-4),('IWM','IWM',.0245,3e-4),('XLF','XLF',.0245,3e-4),('XLE','XLE',.0245,3e-4),('EEM','EEM',.0245,3e-4),('TLT','TLT',.0245,3e-4),('IEF','IEF',.0245,3e-4),('LQD','LQD',.0245,3e-4),('HYG','HYG',.0245,3e-4),('GLD(train)','GLD',.0072,.3e-4),('SLV','SLV',.0072,4.5e-4),('GDX','GDX',.0245,3e-4),('EURUSD','EURUSD=X',.0105,.8e-4),('USDJPY','JPY=X',.0102,.8e-4),('GBPUSD','GBPUSD=X',.011,1e-4),('AUDUSD','AUDUSD=X',.0177,.8e-4)):
    d=load(y)
    if 'adj' in d and y in('SPY','QQQ','IWM','XLF','XLE','EEM','TLT','IEF','LQD','HYG','GDX','GLD','SLV'):
        f=d.adj/d.close; d=d.assign(open=d.open*f,high=d.high*f,low=d.low*f,close=d.adj)
    st=max(pd.Timestamp('2000-01-01'),d.index[0])
    for side in (1,-1):
        s,p,n=book(d,side=side,mark=m,cost=c,start=str(st.date()))
        if y.endswith('=X'): pass
        print(f"{nm:11s} side {side:+d}",fmt(stats(s)),'n/y %.0f'%(n/stats(s)['yrs']),'| 2010+ Sh %.2f'%stats(s['2010':])['sharpe'])
