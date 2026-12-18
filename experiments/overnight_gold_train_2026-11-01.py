# Gold overnight long, ForexTrade Train ONLY (ends 2019-08-14). Nothing later is read for P&L.
import pandas as pd, numpy as np
d=pd.read_parquet(r"D:\ForexTrade\data\processed\XAUUSD_15min_long.parquet")
tc=[c for c in d.columns if 'time' in c.lower() or c=='t'][0]; print(d.columns.tolist(),len(d))
d[tc]=pd.to_datetime(d[tc],utc=True); d=d.set_index(tc).sort_index()
d=d[d.index<"2019-08-15"]; print(d.index.min(),d.index.max())
o=d['open']
def legs(en_fn):
    r=[]
    days=pd.date_range(d.index.min().normalize(),d.index.max().normalize(),freq='D')
    for day in days:
        if day.dayofweek>3: continue
        a,b=en_fn(day)
        ia=o.index.searchsorted(a); ib=o.index.searchsorted(b)
        if ia>=len(o) or ib>=len(o): continue
        if o.index[ia]-a>pd.Timedelta(minutes=30) or o.index[ib]-b>pd.Timedelta(minutes=30): continue
        r.append((a,o.iloc[ib]/o.iloc[ia]-1))
    return pd.Series([x[1] for x in r],index=[x[0] for x in r])
utc=lambda day,h1,h2:(day+pd.Timedelta(hours=h1),day+pd.Timedelta(hours=24+h2))
def ny_ldn(day):
    a=(day.tz_localize(None)+pd.Timedelta(hours=16)).tz_localize("America/New_York").tz_convert("UTC")
    b=(day.tz_localize(None)+pd.Timedelta(hours=32)).tz_localize("Europe/London").tz_convert("UTC")
    return a,b

x=legs(ny_ldn); import sys
y=x.groupby(x.index.year)
print("primary 16NY-08LDN n",len(x),"mean",round(x.mean()*1e4,2),"worst night %",round(x.min()*100,2),"best %",round(x.max()*100,2))
tab={k:(round(g.mean()*1e4,2),len(g)) for k,g in y}; print(tab)
full=[k for k,g in y if len(g)>=150]
print("years >1.765bp gross:",sum(tab[k][0]>1.765 for k in full),"of",len(full),"| >0 net of 1.765:",sum(tab[k][0]-1.765>0 for k in full))
ex=x[~x.index.year.isin([2011,2012,2013])]; print("ex 2011-13 mean",round(ex.mean()*1e4,2),"t",round(ex.mean()/ex.std()*len(ex)**.5,2),"n",len(ex))
s5=x.sort_values(); print("drop top5 mean",round(s5.iloc[:-5].mean()*1e4,2))
print("night loss worse than 1%:",(x<-.01).sum(),"per yr",round((x<-.01).sum()/10.4,1),"worse than 2%:",(x<-.02).sum())
for lev in (1.0,1.25,1.5):
    print("lev",lev,"worst night % equity",round(x.min()*lev*100,2))
# buy and hold + D1 long/flat, Train only, no swap and Valetax nominal swap
c=d['close'].resample('1D').last().dropna(); r=c.pct_change().fillna(0); yrs=(c.index[-1]-c.index[0]).days/365.25
def st(rr,n):
    e=(1+rr).cumprod(); ca=e.iloc[-1]**(1/yrs)-1; dd=(e/e.cummax()-1).min(); print(f"{n:30s} CAGR {ca*100:5.1f}% DD {dd*100:6.1f}% R/DD {ca/abs(dd):.2f}")
sw=.0195/len(c)*yrs
st(r,"B&H no swap"); st(r-sw,"B&H Valetax swap 1.95%/yr")
for n in (100,200):
    p=(c>c.rolling(n).mean()).astype(float).shift(1).fillna(0); ch=p.diff().abs().fillna(0)
    st(r*p-ch*.875e-4,f"long/flat SMA{n} no swap"); st(r*p-sw*p-ch*.875e-4,f"long/flat SMA{n} Valetax swap")
