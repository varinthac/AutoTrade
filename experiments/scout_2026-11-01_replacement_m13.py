import os,sys,numpy as np,pandas as pd,warnings
warnings.filterwarnings('ignore')
sys.path.insert(0,r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code")
from lib import *
src=open(r"C:\Users\Varintha\AppData\Local\Temp\claude\D--AutoTrade\cfc1f400-e8fd-4756-939e-cc15d4663e29\scratchpad\code\m10.py").read()
exec(src[src.index("irx=load"):src.index("ndx=load('^NDX')")])
ndx=load('^NDX')
for X in (.25,.30):
    s=ibs_book(ndx,X)[0]
    print(X,'worst day 1x %.1f%%, days<-2%%/yr %.1f (2000-2025-10), %.1f (2010+), days<-3%%/yr %.1f'%(s.min()*100,(s<-.02).sum()/25.8,(s['2010':]<-.02).sum()/15.8,(s<-.03).sum()/25.8))
