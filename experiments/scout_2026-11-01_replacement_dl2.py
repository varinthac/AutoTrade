import urllib.request,time,os,sys,urllib.parse
out=sys.argv[1]
for s in sys.argv[2:]:
    fn=os.path.join(out,s.replace('^','_').replace('=','-')+'.json')
    u=f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?period1=0&period2=1800000000&interval=1d&events=div%7Csplit"
    try:
        r=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}); b=urllib.request.urlopen(r,timeout=30).read(); open(fn,'wb').write(b); print(s,len(b))
    except Exception as e: print(s,'ERR',e)
    time.sleep(.5)
