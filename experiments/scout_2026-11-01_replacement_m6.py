import sys,numpy as np,pandas as pd
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
exec(open(r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code\m5.py").read().split('print("(a)')[0].split("irx=load")[1].join(["irx=load",""]) if False else "")
irx=load('^IRX')['close'].ffill()/100
src=open(r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code\m5.py").read()
exec(src[src.index('def book'):src.index('print("(a)')])
P=r"D:\ForexTrade\data\processed"
def h1(sym):
    d=pd.read_parquet(rf"{P}\{sym}_H1.parquet")
    d['time_utc']=pd.to_datetime(d['time_utc']); d=d.set_index('time_utc').sort_index()
    if getattr(d.index,'tz',None) is not None: d.index=d.index.tz_localize(None)
    return d[['open','high','low','close']]
def d1_ny(d,end):
    # NY-17:00 day boundary (FX convention)
    x=d[d.index<=end].copy()
    ny=x.index.tz_localize('UTC').tz_convert('America/New_York').tz_localize(None)+pd.Timedelta(hours=7)
    x['day']=ny.normalize()
    g=x.groupby('day').agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),n=('close','size'))
    g=g[g.n>=18].drop(columns='n'); g=g[g.index.weekday<5]; return g
print('(e) FX with real H1 -> NY-close D1, cut 2025-10-31')
for s,m,c in (('EURUSD',.0105,.8e-4),('GBPUSD',.0109,1e-4),('AUDUSD',.0177,.8e-4),('NZDUSD',.0122,1e-4)):
    d=d1_ny(h1(s),'2025-10-31')
    d=d[d.index>='2003-01-01']
    for side in (1,-1):
        z,p,n=book(d,side=side,mark=m,cost=c,start='2003-01-01')
        # overnight financing formula in book uses US r; for FX neutralise r: use mark only
        print(s,f"side {side:+d}",fmt(stats(z)),'n/y %.0f'%(n/stats(z)['yrs']),'| 2010+ Sh %.2f'%stats(z['2010':])['sharpe'],'| 2016+ Sh %.2f'%stats(z['2016':])['sharpe'])
print('(f) index CFD-native H1 (cash-session OHLC from H1 bars; entry & exit = last bar close at/before 16:00 NY)')
def cash(d,end='2025-10-31'):
    x=d[d.index<=end]
    ny=x.index.tz_localize('UTC').tz_convert('America/New_York').tz_localize(None)
    x=x.assign(ny=ny); x=x[(x.ny.dt.hour>=9)&(x.ny.dt.hour<16)]  # bars 09:xx..15:xx
    x['day']=x.ny.dt.normalize()
    g=x.groupby('day').agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),n=('close','size'))
    return g[g.n>=6].drop(columns='n')
for s,y in (('US500','^GSPC'),('USTEC','^NDX')):
    d=cash(h1(s)); print(s,d.index[0],d.index[-1],len(d))
    yy=load(y).reindex(d.index); print('  corr daily ret CFD vs cash',round(d.close.pct_change().corr(yy.close.pct_change()),3),'mean abs close diff %',round(((d.close/yy.close-1).abs().median())*100,3))
    z,p,n=book(d,start='2010-11-01')
    print('  CFD-native',fmt(stats(z)),'n/y %.0f'%(n/stats(z)['yrs']))
    for a,b in (('2011','2014'),('2015','2019'),('2020','2022'),('2023','2025-10')):
        print('   ',a,b,fmt(stats(z[a:b])))
    z2,p2,n2=book(yy.dropna(),start='2010-11-01'); print('  Yahoo same window',fmt(stats(z2)))
