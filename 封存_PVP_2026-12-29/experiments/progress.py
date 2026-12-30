"""分配進度盤點：每下傷害一律填實測值，重算全部錄影，逐場列出四項損血的預測、實測與是否算中。
python experiments/progress.py [--n 60] [--seed 3000]　結果同時寫到 experiments/progress.json
算中＝差在該方總血 10% 內。用實測傷害，所以這裡的誤差只來自分配，不含係數錯。
"""
import sys,os,json,argparse
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ProcessPoolExecutor
import compare as K
from combat_sim import P0
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--n',type=int,default=60); ap.add_argument('--seed',type=int,default=3000); a=ap.parse_args()
    B,Y,pool=K.load(); names=list(B); out={}
    with ProcessPoolExecutor(max_workers=max(1,(os.cpu_count() or 4)-2)) as ex:
        R=list(ex.map(K.job,[(n,B[n],dict(P0),a.n,a.seed) for n in names]))
    for n,r in zip(names,R):
        L=[pool[n][i] for i in range(4)]; e=[(r[i]-Y[n][i])/L[i]*100 if L[i] and (r[i]>0 or Y[n][i]>0) else None for i in range(4)]
        out[n]=dict(pred=[round(x) for x in r],real=[round(x) for x in Y[n]],pool=[round(x) for x in L],err=[None if x is None else round(x,1) for x in e],hit=sum(x is not None and abs(x)<=10 for x in e),items=sum(x is not None for x in e))
    json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'progress.json'),'w',encoding='utf8'),ensure_ascii=False,indent=0)
    ab=lambda o:sum(abs(x) for x in o['err'] if x is not None)
    for n,o in sorted(out.items(),key=lambda x:-ab(x[1])): print(n+('*' if n in K.EXTRA else ''),f"{o['hit']}/{o['items']}",'誤差%',o['err'])
    print(len(out),'場；算中',sum(o['hit'] for o in out.values()),'/',sum(o['items'] for o in out.values()),'；四項全中',sum(o['hit']==o['items'] for o in out.values()),'場（沒兵或雙方皆 0 的項目不計）')
if __name__=='__main__': main()
