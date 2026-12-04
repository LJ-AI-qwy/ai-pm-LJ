"""阶段3成本实测：50 题 × 3 次，token 与金额 p50/p95。
输入从 C 的三 CSV 真实派生，不造数；单价查证 2026-12-04，峰谷分时。
"""
import os,csv,json,statistics
from pathlib import Path
from datetime import datetime
from collections import defaultdict
import urllib.request

REF = Path(__file__).resolve().parent.parent/".项目C_最小闭环.ref"
OUT = Path(__file__).resolve().parent
PRICE={"peak":{"in":2.0,"out":8.0},"offpeak":{"in":1.0,"out":4.0}}
PEAK_H={9,10,11,14,15,16,17}

def band(): return "peak" if datetime.now().hour in PEAK_H else "offpeak"

def call(prompt):
    key=os.environ["DEEPSEEK_API_KEY"]
    body=json.dumps({"model":"deepseek-flash",
      "messages":[{"role":"system","content":"依据数字给一句投放判断，不得承诺效果。50字内。"},
                  {"role":"user","content":prompt}],
      "max_tokens":500,"stream":False}).encode()
    req=urllib.request.Request("https://api.deepseek.com/v1/chat/completions",data=body,method="POST")
    req.add_header("Authorization","Bearer "+key);req.add_header("Content-Type","application/json")
    with urllib.request.urlopen(req,timeout=90) as r: j=json.loads(r.read().decode("utf8","ignore"))
    content=str(j["choices"][0]["message"]["content"] or "").strip()
    if not content: raise RuntimeError("静默失效：空 content")
    u=j["usage"]; b=band(); p=PRICE[b]
    cost=(u["prompt_tokens"]*p["in"]+u["completion_tokens"]*p["out"])/1e6
    return {"pt":u["prompt_tokens"],"ct":u["completion_tokens"],"tt":u["total_tokens"],
            "band":b,"cost":round(cost,8),"content":content[:80]}

def main():
    detail=list(csv.DictReader(open(REF/"delivery_detail.csv",encoding="utf-8")))
    # 50 题：从 894 行里按 advertiser 取前 50 个真实组合（不造数）
    seen=[]
    for r in detail:
        k=(r["channel"],r["advertiser_code"],r["week_start"])
        if k not in seen: seen.append(k)
        if len(seen)>=50: break
    rows=[]
    for i,k in enumerate(seen):
        ch,adv,wk=k
        sub=[r for r in detail if r["channel"]==ch and r["advertiser_code"]==adv and r["week_start"]==wk]
        leads=sum(int(float(r["leads"] or 0)) for r in sub)
        cost=sum(float(r["cost"] or 0) for r in sub)
        reach=sum(int(float(r["reach"] or 0)) for r in sub)
        prompt=f"渠道{ch} 广告主{adv} 周{wk}：触达{reach} 线索{leads} 成本{cost:.2f}。给一句投放判断。"
        for rep in range(3):
            tries=0; rec=None
            while tries<3 and rec is None:
                tries+=1
                try: rec=call(prompt)
                except RuntimeError:
                    if tries==3: raise
            rec.update({"q":i+1,"rep":rep+1,"channel":ch,"advertiser":adv,"retries":tries-1})
            rows.append(rec)
            if (i*3+rep+1)%15==0: print("progress",i*3+rep+1,"/150",flush=True)
    def pct(vals,p):
        v=sorted(vals); return v[min(len(v)-1,int(len(v)*p))]
    tt=[r["tt"] for r in rows]; cs=[r["cost"] for r in rows]
    out={"n":len(rows),"questions":len(seen),"reps":3,"model":"deepseek-flash",
         "price_source":"公开定价查证 2026-12-04；deepseek-flash 高峰 in2/out8 元每百万，空闲减半",
         "bands":sorted({r["band"] for r in rows}),
         "retries_total":sum(r["retries"] for r in rows),
         "tokens":{"p50":pct(tt,.5),"p95":pct(tt,.95),"min":min(tt),"max":max(tt),"mean":round(statistics.mean(tt),1)},
         "cost_cny":{"p50":pct(cs,.5),"p95":pct(cs,.95),"min":min(cs),"max":max(cs),"mean":round(statistics.mean(cs),8),"total":round(sum(cs),6)},
         "rows":rows}
    fn=OUT/"e_cost_result.json"
    json.dump(out,open(fn,"w",encoding="utf-8"),ensure_ascii=False,indent=2)
    print("saved",fn.name)
    print("tokens p50/p95",out["tokens"]["p50"],out["tokens"]["p95"])
    print("cost p50/p95",out["cost_cny"]["p50"],out["cost_cny"]["p95"],"total",out["cost_cny"]["total"])
if __name__=="__main__": main()
