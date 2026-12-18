import pandas as pd, numpy as np, math
d=pd.read_parquet(r"D:\ForexTrade\data\processed\USTEC_H1.parquet")
print(d.columns.tolist(), len(d)); print(d.head(2).to_string()); 
tc='time_utc' if 'time_utc' in d else d.columns[0]
d[tc]=pd.to_datetime(d[tc],utc=True); d=d.set_index(tc).sort_index()
d=d[d.index<"2025-11-01"]   # holdout untouched
print(d.index.min(),d.index.max())
ny=d.index.tz_convert("America/New_York")
sess=(ny+pd.Timedelta(hours=7)).date   # 17:00 NY roll
b=d.groupby(sess).agg(o=('open','first'),h=('high','max'),l=('low','min'),c=('close','last'),n=('close','size'))
b.index=pd.to_datetime(b.index); b=b[b.n>=15]
print("daily bars",len(b),b.index.min(),b.index.max())
b['ibs']=(b.c-b.l)/(b.h-b.l); r=b.c.pct_change(); b['rv']=r.rolling(20).std()*252**.5
def run(gate,swap_bp=3.35,cost_bp=1.5,start=None,end=None):
    x=b.loc[start:end]; dr=pd.Series(0.0,index=x.index); tr=[]; i=0; idx=x.index; c=x.c.values;h=x.h.values
    ibs=x.ibs.values; rv=x.rv.values
    while i<len(x)-1:
        if ibs[i]<0.20 and (gate is None or rv[i]<=gate):
            e=i; j=i+1; 
            while True:
                dr.iloc[j]+=c[j]/c[j-1]-1-swap_bp/1e4
                if c[j]>h[j-1] or j-e>=5 or j==len(x)-1: break
                j+=1
            dr.iloc[j]-=cost_bp/1e4; tr.append(c[j]/c[e]-1-cost_bp/1e4-(j-e)*swap_bp/1e4); i=j
        i+=1
    eq=(1+dr).cumprod(); yrs=(idx[-1]-idx[0]).days/365.25; cagr=eq.iloc[-1]**(1/yrs)-1; dd=(eq/eq.cummax()-1).min()
    sh=dr.mean()/dr.std()*252**.5; t=np.array(tr); w=t[t>0].sum(); l=-t[t<=0].sum()
    return dict(sharpe=round(sh,2),cagr=round(cagr*100,1),dd=round(dd*100,1),rdd=round(cagr/abs(dd),2),n=len(t),tr_yr=round(len(t)/yrs,1),bp=round(t.mean()*1e4,1),PF=round(w/l,2),expo=round((dr!=0).mean(),2))
for lab,g in (("no gate",None),("gate .30",.30),("gate .25",.25)):
    print(lab,"ALL",run(g))
    for a,z in (("2010","2014"),("2015","2019"),("2020","2022"),("2023","2025-10-31")):
        print("   ",a,z,run(g,start=a,end=z))
print("zero swap/cost gate .30",run(.30,0,0))
print("B&H sharpe",round(r.mean()/r.std()*252**.5,2),"cagr",round(((b.c.iloc[-1]/b.c.iloc[0])**(365.25/(b.index[-1]-b.index[0]).days)-1)*100,1))
