import pandas as pd, numpy as np
p=r"D:\ForexTrade\data\processed\XAUUSD_D1_long.parquet"
d=pd.read_parquet(p); print(d.columns.tolist()[:10], d.index[:2], len(d))
print(d.t.head(2).tolist(), d.t.dtype, d.src.value_counts().to_dict())
d['t']=pd.to_datetime(d['t'],unit='s') if str(d.t.dtype).startswith(('int','float')) else pd.to_datetime(d['t'])
d=d.set_index('t').sort_index()
if getattr(d.index,'tz',None) is not None: d.index=d.index.tz_localize(None)
d=d[~d.index.duplicated()]
c=d['close'] if 'close' in d else d['Close']
print(c.index.min(), c.index.max(), c.iloc[0], c.iloc[-1])
# extend to live end from AutoTrade H1
h=pd.read_csv(r"D:\AutoTrade\data\historical\XAUUSD_H1.csv"); print(h.columns.tolist())
tc=[x for x in h.columns if 'time' in x.lower()][0]
h[tc]=pd.to_datetime(h[tc]); hd=h.set_index(tc)['close'].resample('1D').last().dropna()
print("H1 d range",hd.index.min(),hd.index.max())
extra=hd[hd.index>c.index.max()]; c=pd.concat([c,extra]); print("ext",len(extra),c.index.max())
sw=0.0485/252   # long swap as fraction of notional per trading day (from -$53.2/lot/night at ~$4000)
cost=0.00005    # spread round trip half-ish per switch
ret=c.pct_change().fillna(0)
def stats(r,name):
    eq=(1+r).cumprod(); yrs=(r.index[-1]-r.index[0]).days/365.25
    cagr=eq.iloc[-1]**(1/yrs)-1; dd=(eq/eq.cummax()-1).min(); vol=r.std()*252**.5
    print(f"{name:34s} CAGR {cagr*100:6.2f}%  maxDD {dd*100:7.2f}%  vol {vol*100:5.1f}%  Calmar {cagr/abs(dd):.2f}")
def rule(n):
    pos=(c>c.rolling(n).mean()).astype(float).shift(1).fillna(0)
    chg=pos.diff().abs().fillna(0)
    return pos, ret*pos - sw*pos - chg*cost
for name,(a,b) in {"ALL 2009-now":(None,None),"2009-2011 bull":("2009","2011"),"2012-2015 bear":("2012","2015"),"2016-2018 side":("2016","2018"),"2019-2021":("2019","2021-07-21"),"AT Train 21-24":("2021-07-22","2024-07-21"),"AT Val 24-25":("2024-07-22","2025-07-21"),"post-Test live 26-07-22+":("2026-07-22",None)}.items():
    print("==",name)
    s=lambda x:x.loc[a:b] if a else x
    if name.startswith("AT Val") : pass
    stats(s(ret-sw),"B&H CFD long (with swap)")
    stats(s(ret),"B&H no swap")
    for n in (50,100,200):
        pos,r=rule(n); stats(s(r),f"long/flat SMA{n} (swap)")
        if name.startswith("ALL"): print("   exposure",round(pos.mean(),3),"switches/yr",round(pos.diff().abs().sum()/((c.index[-1]-c.index[0]).days/365.25),1))
# live-window gold move
print(c.loc["2026-07-22":].iloc[[0,-1]], c.loc["2026-07-22":].max())
