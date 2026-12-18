import urllib.request,json,time,os,sys,urllib.parse
out=sys.argv[1]
syms="""TQQQ SQQQ
GC=F SI=F CL=F BZ=F NG=F HG=F ZN=F ZB=F ZF=F
^GSPC ^NDX ^DJI ^RUT ^GDAXI ^N225 ^FTSE ^AXJO ^HSI ^FCHI ^STOXX50E ^IRX ^VIX ^VIX3M ^VVIX
SPY QQQ IWM EEM EFA TLT IEF LQD HYG GLD IAU SLV GDX USO UNG XLE XLF FXI EWJ VXX SVXY UVXY DBC""".split()
for s in syms:
    fn=os.path.join(out,s.replace('^','_').replace('=','-')+'.json')
    if os.path.exists(fn) and os.path.getsize(fn)>1000: continue
    u=f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?period1=0&period2=1800000000&interval=1d&events=div%7Csplit"
    for a in range(3):
        try:
            r=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'})
            b=urllib.request.urlopen(r,timeout=30).read()
            open(fn,'wb').write(b); print(s,len(b)); break
        except Exception as e:
            print(s,'ERR',e); time.sleep(4)
    time.sleep(0.6)
