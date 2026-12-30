# python experiments/fix_body.py 場次 起始血 每下傷害 下數 [每下 下數…]：依錄影畫面重寫對手本體扣血
import json,os,sys
n,h,*r=sys.argv[1],int(sys.argv[2]),*map(int,sys.argv[3:]); p=os.path.join(os.path.dirname(os.path.abspath(__file__)),"battles",n+".json"); d=json.load(open(p,encoding="utf-8")); ev=[]; d["first"]["RH"]=[d["first"]["RS"][0],h]; t=d["t0"]+3.1
for v,c in zip(r[::2],r[1::2]):
    for _ in range(c): h-=v; t+=.01; ev.append([round(t,3),"RH",v,h])
d["ev"]=sorted([e for e in d["ev"] if e[1]!="RH"]+ev); json.dump(d,open(p,"w",encoding="utf-8")); print(n,"本體剩",h)
