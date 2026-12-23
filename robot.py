import os, time, uuid, requests
BASE="https://api.fivesocket.com/v1"
KEY=os.environ["FIVESOCKET_KEY"].strip()
H={"Authorization":f"Bearer {KEY}"}
VOLUME=os.environ.get("VOLUME","0.01")
def get(p,**q):
    for i in range(6):
        r=requests.get(BASE+p,headers=H,params=q,timeout=60)
        if r.status_code not in (202,429,503):
            if not r.ok: print("error",r.status_code,r.text[:500])
            r.raise_for_status(); return r.json()
        time.sleep(int(r.headers.get("Retry-After",5)) if str(r.headers.get("Retry-After","")).isdigit() else 5)
    r.raise_for_status()
def ema(v,n):
    k=2/(n+1); o=[]; p=v[0]
    for i,x in enumerate(v): p=x if i==0 else x*k+p*(1-k); o.append(p)
    return o
def rsi(c):
    g=sum(max(c[i]-c[i-1],0) for i in range(len(c)-14,len(c))); l=sum(max(c[i-1]-c[i],0) for i in range(len(c)-14,len(c)))
    return 100 if l==0 else 100-100/(1+g/l)
acc=get("/accounts")["data"][0]["id"]
bal=get(f"/accounts/{acc}/balance"); print("balance",bal.get("balance"),bal.get("equity"),bal.get("currency"))
syms=get(f"/accounts/{acc}/symbols")
rows=syms.get("data") or syms.get("symbols") or []
names=[x.get("symbol") or x.get("name") if isinstance(x,dict) else x for x in rows]
gold=[n for n in names if n and ("XAU" in n.upper() or "GOLD" in n.upper())]
print("gold symbols",gold)
SYMBOL=os.environ.get("SYMBOL") or (gold[0] if gold else "XAUUSD")
print("symbol",SYMBOL)
pos=get(f"/accounts/{acc}/positions").get("positions",[])
if any(p.get("symbol")==SYMBOL for p in pos): print("position open, skip"); raise SystemExit
def candles(tf):
    d=get(f"/accounts/{acc}/candles",symbol=SYMBOL,timeframe=tf,count=200)["data"]
    return [(float(x["open"]),float(x["high"]),float(x["low"]),float(x["close"])) for x in d]
m=candles("M15"); h=candles("H1")
if len(m)<55 or len(h)<55: print("not enough candles"); raise SystemExit
mc=[x[3] for x in m]; hc=[x[3] for x in h]; price=mc[-1]
atr=sum(max(m[i][1]-m[i][2],abs(m[i][1]-m[i-1][3]),abs(m[i][2]-m[i-1][3])) for i in range(len(m)-14,len(m)))/14
buy=sell=0
he20,he50=ema(hc,20),ema(hc,50)
if he20[-1]>he50[-1] and hc[-1]>he20[-1]: buy+=1
if he20[-1]<he50[-1] and hc[-1]<he20[-1]: sell+=1
sh=[m[i][1] for i in range(2,len(m)-2) if m[i][1]>m[i-1][1] and m[i][1]>m[i-2][1] and m[i][1]>=m[i+1][1] and m[i][1]>=m[i+2][1]]
sl_=[m[i][2] for i in range(2,len(m)-2) if m[i][2]<m[i-1][2] and m[i][2]<m[i-2][2] and m[i][2]<=m[i+1][2] and m[i][2]<=m[i+2][2]]
if len(sh)>=2 and len(sl_)>=2:
    if sh[-1]>sh[-2] and sl_[-1]>sl_[-2]: buy+=1
    if sh[-1]<sh[-2] and sl_[-1]<sl_[-2]: sell+=1
    if sl_[-1]<sl_[-2] and price>sh[-2]: buy+=2
    if sh[-1]>sh[-2] and price<sl_[-2]: sell+=2
r=rsi(mc)
if r>75 or r<25: print("rsi extreme",r); raise SystemExit
print("buy",buy,"sell",sell,"price",price,"rsi",round(r,1))
side=None
if buy>=3 and buy>sell: side="buy"
if sell>=3 and sell>buy: side="sell"
if not side: print("no signal"); raise SystemExit
sl=price-atr*1.5 if side=="buy" else price+atr*1.5
tp=price+atr*3 if side=="buy" else price-atr*3
pol=requests.put(f"{BASE}/accounts/{acc}/execution",headers={**H,"Idempotency-Key":"policy-"+SYMBOL},json={"symbols":[{"symbol":SYMBOL,"maxVolume":"0.10"}]},timeout=60)
print("policy",pol.status_code,pol.text[:200])
oid="r"+uuid.uuid4().hex[:20]
order=requests.post(f"{BASE}/accounts/{acc}/execution/orders",headers={**H,"Idempotency-Key":oid},json={"clientOrderId":oid,"symbol":SYMBOL,"side":side,"type":"market","volume":VOLUME,"stopLoss":f"{sl:.2f}","takeProfit":f"{tp:.2f}","magic":"77001"},timeout=240)
print("order",order.status_code,order.text[:500])
