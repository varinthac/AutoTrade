import sys,numpy as np,pandas as pd
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
pd.set_option('display.width',200,'display.max_rows',200)
END='2024-07-21'   # every portfolio holds gold => hard stop before AutoTrade Val/Test
# name: yahoo, sign(+1 price is USD per unit; -1 = inverse quote), cls, oneway cost bp, long swap %/yr today, short swap %/yr today, markup m %/yr
fx=[('EURUSD','EURUSD=X',1,0.8,-2.56,0.45),('GBPUSD','GBPUSD=X',1,1.0,-1.01,-1.17),('AUDUSD','AUDUSD=X',1,0.8,-1.14,-2.40),('NZDUSD','NZDUSD=X',1,1.0,-2.04,-0.40),
    ('USDJPY','JPY=X',-1,0.8,1.88,-3.91),('USDCHF','CHF=X',-1,1.0,2.46,-5.52),('USDCAD','CAD=X',-1,1.0,0.57,-2.54)]
U={}
for n,y,s,c,l,sh in fx: U[n]=dict(y=y,sign=s,cls='fx',cost=c,sl=l if s==1 else -sh, ss=sh if s==1 else -l, m=-(l+sh)/2)
# for inverse quotes: we model the USD-per-foreign return; "long" in model = short USDxxx
for n,y,cl,c,m in [('US500','^GSPC','eq',0.8,4.4),('USTEC','^NDX','eq',0.6,4.4),('US30','^DJI','eq',0.6,4.4),('US2000','^RUT','eq',1.5,4.4),('DE40','^GDAXI','eq',1.0,4.4),('JP225','^N225','eq',1.5,4.4),('UK100','^FTSE','eq',1.0,4.4),('AUS200','^AXJO','eq',1.5,4.4),('HK50','^HSI','eq',2.5,4.4),('F40','^FCHI','eq',1.2,4.4)]:
    U[n]=dict(y=y,sign=1,cls=cl,cost=c,m=m,sl=-(3.4+m),ss=(3.4-m))
U['XAU']=dict(y='GLD',sign=1,cls='cmd',cost=0.25,m=0.72,sl=-4.81,ss=3.38)
U['XAG']=dict(y='SLV',sign=1,cls='cmd',cost=4.5,m=0.72,sl=-5.6,ss=3.9)
U['XTI']=dict(y='CL=F',sign=1,cls='cmd',cost=3.5,m=1.0,sl=1.0,ss=-3.0)
U['XBR']=dict(y='BZ=F',sign=1,cls='cmd',cost=3.5,m=1.0,sl=3.0,ss=-6.0)
U['BND10']=dict(y='IEF',sign=1,cls='bond',cost=3.0,m=2.45,sl=-5.88,ss=0.98)
U['BND20']=dict(y='TLT',sign=1,cls='bond',cost=3.0,m=2.45,sl=-5.88,ss=0.98)
def panel(names):
    R={}
    for n in names:
        u=U[n]; d=load(u['y'],END)
        # GLD/SLV/IEF/TLT adj=total return; indices price only
        p=d['adj'] if u['cls'] in('cmd','bond') and u['y'] in('GLD','SLV','IEF','TLT') else d['close']
        r=p.pct_change()
        if u['sign']<0: r=(1/p).pct_change()
        r=r.where(r.abs()<0.25)
        R[n]=r
    R=pd.DataFrame(R).sort_index()
    bd=pd.bdate_range(R.index.min(),R.index.max()); R=R.reindex(bd).fillna(0.0).where(pd.DataFrame(R).reindex(bd).notna().cumsum()>0)
    return R
def run(names,sig='mop',rb='M',fin='today',port_vol=.10,lot=None,equity=None,cap=None,verbose=False):
    R=panel(names); idx=R.index
    live=R.notna()
    cum=(1+R.fillna(0)).cumprod().where(live)
    vol=np.sqrt((R**2).ewm(com=60,min_periods=60).mean()*261).clip(lower=.02)
    if sig=='mop': S=np.sign(cum/cum.shift(261)-1)
    else: S=(np.sign(cum/cum.shift(22)-1)+np.sign(cum/cum.shift(65)-1)+np.sign(cum/cum.shift(261)-1))/3
    if rb=='M':
        flag=pd.Series(idx.to_period('M'),index=idx); flag=flag!=flag.shift(1)
    else: flag=pd.Series(idx.weekday==0,index=idx)
    raw=(S/vol).where(flag).ffill()
    n=live.sum(axis=1).clip(lower=1)
    w=raw.div(np.sqrt(n),axis=0)*1.0        # unit: each asset targets 1/sqrt(N) vol, portfolio ex-ante ~ 1 @ zero corr
    w=w.shift(1).fillna(0)                  # trade next day
    gross=(w*R.fillna(0)).sum(axis=1)
    # scale k on full sample so realised gross vol = port_vol (hindsight in k only; Sharpe unaffected)
    k=port_vol/(gross[gross.index>=gross.ne(0).idxmax()].std()*261**.5)
    W=w*k
    if cap: W=W.clip(-cap,cap)
    costs=pd.Series({n:U[n]['cost']/1e4 for n in names})
    turn=W.diff().abs().fillna(0)
    tc=(turn*costs).sum(axis=1)
    if fin=='today':
        sl=pd.Series({n:U[n]['sl']/100/365 for n in names}); ss=pd.Series({n:U[n]['ss']/100/365 for n in names})
        f=(W.clip(lower=0)*sl+(-W.clip(upper=0))*ss).sum(axis=1)*1.4   # calendar days per bday
    elif fin=='markup':
        m=pd.Series({n:U[n]['m']/100/261 for n in names}); f=-(W.abs()*m).sum(axis=1)
    else: f=0*tc
    net=(W*R.fillna(0)).sum(axis=1)-tc+f
    start=net[net!=0].index[0]
    return net[start:],W[start:],dict(tc=tc[start:].sum()/((len(net)-idx.get_loc(start))/261)*100,fin=f[start:].sum()/((len(net)-idx.get_loc(start))/261)*100,avg_gross_lev=W[start:].abs().sum(axis=1).mean(),turn=turn[start:].sum().sum()/((len(net)-idx.get_loc(start))/261))
if __name__=='__main__':
    FX=[n for n in U if U[n]['cls']=='fx']; EQ=[n for n in U if U[n]['cls']=='eq']; CM=['XAU','XAG','XTI','XBR']; B=['BND10','BND20']
    sets={'ALL-ideal':FX+EQ+CM+B,'FX7':FX,'EQ10':EQ,'CMD':CM,'FX+EQ+CMD (no bonds)':FX+EQ+CM}
    for nm,s in sets.items():
        for sg,rb in (('mop','M'),('hurst','W')):
            print(f"--- {nm} sig={sg}/{rb}")
            for fin in ('none','markup','today'):
                net,W,x=run(s,sg,rb,fin)
                print(f"  fin={fin:7s}",fmt(stats(net,261)),f"tc {x['tc']:.2f}%/y fin {x['fin']:.2f}%/y lev {x['avg_gross_lev']:.2f} turn {x['turn']:.1f}x/y")
    net,W,x=run(sets['ALL-ideal'],'hurst','W','today')
    print('per-period Sharpe, ALL-ideal hurst/W today-swap:')
    for a,b in (('2004','2008'),('2009','2012'),('2013','2016'),('2017','2020'),('2021','2024-07')):
        print(a,b,fmt(stats(net[a:b],261)))
    net,W,x=run(sets['ALL-ideal'],'hurst','W','none')
    print('gross by period:')
    for a,b in (('2004','2008'),('2009','2012'),('2013','2016'),('2017','2020'),('2021','2024-07')):
        print(a,b,fmt(stats(net[a:b],261)))
