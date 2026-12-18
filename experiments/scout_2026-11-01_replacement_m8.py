import sys,numpy as np,pandas as pd,warnings,json
warnings.filterwarnings('ignore')
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
import m2
from m2 import *
FX=[n for n in U if U[n]['cls']=='fx']; EQ=[n for n in U if U[n]['cls']=='eq']; CM=['XAU','XAG','XTI','XBR']; B=['BND10','BND20']
# ETF universe (0.1-share CFDs at IC, if Standard has them)
for n,y,c in (('SPY','SPY',3),('QQQ','QQQ',3),('IWM','IWM',3),('EEM','EEM',3),('IEF2','IEF',3),('TLT2','TLT',3),('LQD','LQD',3),('HYG','HYG',3),('GLD2','GLD',3),('SLV2','SLV',4.5),('XLE','XLE',3),('XLF','XLF',3),('FXI','FXI',4),('UNG','UNG',4)):
    U[n]=dict(y=y,sign=1,cls='etf',cost=c,m=2.45,sl=-5.88,ss=.98)
orig_panel=m2.panel
def panel2(names):
    R={}
    for n in names:
        u=U[n]; d=load(u['y'],END)
        p=d['adj'] if u['cls'] in('cmd','bond','etf') and u['y'] not in('CL=F','BZ=F') else d['close']
        r=p.pct_change() if u['sign']>0 else (1/p).pct_change()
        R[n]=r.where(r.abs()<.25)
    R=pd.DataFrame(R).sort_index()
    bd=pd.bdate_range(R.index.min(),R.index.max())
    live=R.reindex(bd).notna().cumsum()>0
    return R.reindex(bd).fillna(0.0).where(live)
m2.panel=panel2
ETF=['SPY','QQQ','IWM','EEM','IEF2','TLT2','LQD','HYG','GLD2','SLV2','XLE','XLF','FXI','UNG']
IDEAL=FX+EQ+CM+B
per=[('2004','2008'),('2009','2014'),('2015','2019'),('2020','2024-07')]
for nm,s in (('CFD-23 ideal',IDEAL),('ETF-14',ETF)):
    for sg,rb in (('mop','M'),('hurst','W')):
        for fin in ('none','markup'):
            net,W,x=run(s,sg,rb,fin)
            net=net['2004':]
            print(f"{nm:12s} {sg:5s} fin={fin:6s} 2004-24:",fmt(stats(net,261)),'lev %.2f'%x['avg_gross_lev'],'| Sh by period',' '.join(f"{stats(net[a:b],261)['sharpe']:+.2f}" for a,b in per))
# lot-quantised at $3000/$3750, today-USD notional per min lot, constant
px={'EURUSD':1161,'GBPUSD':1351,'AUDUSD':1000,'NZDUSD':1000,'USDJPY':1000,'USDCHF':1000,'USDCAD':1000}
print('quantised, today notional of one min-lot (USD) from IC scan/prices:')
minlot={**px,'US500':771,'USTEC':2949,'US30':5323,'US2000':2500,'DE40':2800,'JP225':320,'UK100':1250,'AUS200':590,'HK50':340,'F40':950,'XAU':4000,'XAG':500,'XTI':3100,'XBR':3200,'BND10':22000,'BND20':11500}
for eq in (3000,3750):
    net0,W,x=run(IDEAL,'mop','M','markup',port_vol=.10)
    W=W['2004':]; ml=pd.Series({k:minlot[k]/eq for k in W.columns})
    Q=(W/ml).round()*ml
    R=m2.panel(IDEAL).reindex(W.index).fillna(0)
    Qs=Q
    m=pd.Series({n:U[n]['m']/100/261 for n in Q.columns}); c=pd.Series({n:U[n]['cost']/1e4 for n in Q.columns})
    net=(Qs*R).sum(axis=1)-(Qs.diff().abs().fillna(0)*c).sum(axis=1)-(Qs.abs()*m).sum(axis=1)
    print(f" eq {eq}: quantised MOP",fmt(stats(net,261)),f"avg #positions {(Qs!=0).sum(axis=1).mean():.1f} of {len(Q.columns)}; skipped-by-rounding share {((W!=0)&(Qs==0)).sum().sum()/(W!=0).sum().sum():.2f}")
print('min-lot vol as % of equity at 3000; per-asset vol budget at 8% port vol, N=12: %.2f%%'%(8/12**.5))
vol={'EURUSD':.08,'GBPUSD':.09,'AUDUSD':.11,'NZDUSD':.11,'USDJPY':.09,'USDCHF':.08,'USDCAD':.06,'US500':.17,'USTEC':.22,'US30':.16,'DE40':.18,'JP225':.21,'UK100':.14,'AUS200':.14,'HK50':.24,'F40':.17,'XAU':.18,'XAG':.33,'XTI':.36,'XBR':.34,'BND10':.07,'BND20':.14}
print(' '.join(f"{k}:{minlot[k]*vol[k]/3000*100:.1f}" for k in vol))
