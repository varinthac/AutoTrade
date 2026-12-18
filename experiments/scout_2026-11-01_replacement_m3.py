import sys,numpy as np,pandas as pd
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
irx=load('^IRX')['close'].ffill()/100
IDX={'US500':'^GSPC','USTEC':'^NDX','US30':'^DJI','US2000':'^RUT','DE40':'^GDAXI','JP225':'^N225','UK100':'^FTSE','AUS200':'^AXJO','HK50':'^HSI','F40':'^FCHI'}
MARK=0.044  # measured: (long+short)/2 of IC index swap 2026-09-05
def trades(d,spec,entry='close',start='2000-01-01'):
    d=d[d.index>=start].copy()
    d=d[(d.high>d.low)]
    d['ibs']=(d.close-d.low)/(d.high-d.low)
    c=d.close; 
    delta=c.diff(); up=delta.clip(lower=0).ewm(alpha=1/2,adjust=False).mean(); dn=(-delta.clip(upper=0)).ewm(alpha=1/2,adjust=False).mean(); d['rsi2']=100-100/(1+up/dn)
    d['sma200']=c.rolling(200).mean(); d['sma5']=c.rolling(5).mean()
    out=[];i=0;idx=d.index;n=len(d)
    O=d.open.values;C=c.values;H=d.high.values;IB=d.ibs.values;RS=d.rsi2.values;S2=d.sma200.values;S5=d.sma5.values
    while i<n-2:
        if spec=='ibs1': go=IB[i]<.2
        elif spec=='ibs_hi': go=IB[i]<.2
        elif spec=='rsi2': go=RS[i]<10 and C[i]>S2[i]
        else: raise
        if not go: i+=1; continue
        e=i if entry=='close' else i+1
        px=C[i] if entry=='close' else O[i+1]
        if not px>0: i+=1; continue
        if spec=='ibs1': x=i+1
        elif spec=='ibs_hi':
            x=i+1
            while x<min(n-1,i+5) and C[x]<=H[x-1]: x+=1
        else:
            x=i+1
            while x<min(n-1,i+10) and C[x]<=S5[x]: x+=1
        nights=(idx[x]-idx[e]).days if entry=='close' else (idx[x]-idx[e]).days
        out.append((idx[i],idx[x],C[x]/px-1,nights))
        i=x+ (0)
        i=x
    t=pd.DataFrame(out,columns=['t0','t1','ret','nights']).set_index('t0')
    r=irx.reindex(t.index,method='ffill').fillna(0.02)
    t['fin']=-(r+MARK)*t.nights/365
    t['net']=t.ret+t.fin-2*1.0e-4
    return t
pd.set_option('display.width',200)
print("per-trade bp, IBS<0.2 long; n/yr; gross, net of r+4.4%/yr swap & 2bp RT; t(net). All-day drift per calendar night for reference")
for spec in ('ibs1','ibs_hi','rsi2'):
  for entry in ('close','open'):
    print('==',spec,'entry',entry)
    rows=[]
    for k,y in IDX.items():
        d=load(y); 
        t=trades(d,spec,entry)
        for a,b in (('2000','2009'),('2010','2019'),('2020','2025-10')):
            s=t[a:b]
            if len(s)<10: continue
            yrs=(pd.Timestamp(b+'-12-31' if len(b)==4 else '2025-10-31')-pd.Timestamp(a+'-01-01')).days/365.25
            rows.append((k,a,len(s)/yrs,s.ret.mean()*1e4,s.net.mean()*1e4,s.net.mean()/s.net.std()*len(s)**.5,(s.net>0).mean()*100,s.nights.mean()))
    x=pd.DataFrame(rows,columns=['idx','from','n/yr','gross_bp','net_bp','t','win%','nights'])
    print(x.pivot(index='idx',columns='from',values='net_bp').round(1).to_string())
    print(x.pivot(index='idx',columns='from',values='t').round(1).to_string())
    print('n/yr',x.groupby('from')['n/yr'].mean().round(1).to_dict(),'nights',x.groupby('from')['nights'].mean().round(2).to_dict())
