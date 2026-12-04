"""项目 E · AdOps Copilot 阶段1：有状态诊断图（LangGraph）
纪律：复用 C 的三 CSV 与线下口径；数字由代码算，LLM 只做判断；
      人工确认节点对不可撤销动作做 interrupt；每步留痕可回放。
Key 走环境变量 DEEPSEEK_API_KEY，不写入脚本、不入仓。
"""
import os, json, csv, statistics
from pathlib import Path
from datetime import datetime
from langgraph.graph import StateGraph, END
from typing import TypedDict, Annotated
import urllib.request

REF = Path(__file__).resolve().parent.parent / ".项目C_最小闭环.ref"
OUT = Path(__file__).resolve().parent
PRICE = {  # 元/百万 tokens，deepseek-flash，查证 2026-12-04
    "peak":   {"in": 2.0, "out": 8.0, "cache_hit": 0.2},
    "offpeak":{"in": 1.0, "out": 4.0, "cache_hit": 0.1},
}
WEEKDAYS_PEAK = {9,10,11,14,15,16,17}  # 北京时间高峰小时

def tariff():
    h = datetime.now().hour
    return "peak" if h in WEEKDAYS_PEAK else "offpeak"

def llm(messages, max_tokens=300):
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key: raise RuntimeError("缺 DEEPSEEK_API_KEY")
    body = json.dumps({"model":"deepseek-flash","messages":messages,
                       "max_tokens":max_tokens,"stream":False}).encode()
    req = urllib.request.Request("https://api.deepseek.com/v1/chat/completions",
                                 data=body, method="POST")
    req.add_header("Authorization","Bearer "+key)
    req.add_header("Content-Type","application/json")
    with urllib.request.urlopen(req, timeout=90) as r:
        j = json.loads(r.read().decode("utf8","ignore"))
    u = j.get("usage", {})
    band = tariff()
    p = PRICE[band]
    cost = (u.get("prompt_tokens",0)*p["in"] +
            u.get("completion_tokens",0)*p["out"]) / 1e6
    content = str(j["choices"][0]["message"]["content"] or "").strip()
    if not content:
        raise RuntimeError("静默失效拦截：LLM 返回空 content（finish_reason="
                           +str(j["choices"][0].get("finish_reason"))+"，completion="
                           +str(u.get("completion_tokens"))+")")
    rec = {"band":band, "prompt_tokens":u.get("prompt_tokens"),
           "completion_tokens":u.get("completion_tokens"),
           "total_tokens":u.get("total_tokens"),
           "cost_cny":round(cost,8)}
    return content, rec

# ---- 复用 C 的口径：取数 + 聚合（代码算，不交模型）----
def load_calc():
    detail = list(csv.DictReader(open(REF/"delivery_detail.csv",encoding="utf-8")))
    weeks = sorted({r["week_start"] for r in detail}); wk = weeks[-1]
    from collections import defaultdict
    agg = defaultdict(lambda:{"reach":0,"leads":0,"deals":0,"cost":0.0,"rows":0})
    for r in detail:
        if r["week_start"]!=wk: continue
        a=agg[r["channel"]]; a["rows"]+=1
        for k in ("reach","leads","deals"): a[k]+=int(float(r[k] or 0))
        a["cost"]+=float(r["cost"] or 0)
    return wk, {k:{**v,"cpl":round(v["cost"]/v["leads"],2) if v["leads"] else None}
                for k,v in agg.items()}

class State(TypedDict):
    week: str
    metrics: dict
    anomaly: str
    decision: str
    diagnosis: str
    need_confirm: bool
    human_approved: bool
    final: str
    trace: Annotated[list, lambda a,b:a+b]
    usage: Annotated[list, lambda a,b:a+b]

def node_ingest(s:State):
    wk, m = load_calc()
    return {"week":wk,"metrics":m,
            "trace":[{"node":"ingest","week":wk,"groups":len(m)}]}

def node_detect(s:State):
    lines=[f"{k}: leads={v['leads']} cpl={v['cpl']}" for k,v in s["metrics"].items()]
    msgs=[{"role":"system","content":"你是广告投放诊断助手。只依据给定数字判断是否有异常，"
           "指出哪个渠道最需要关注及理由。不得编造字段，不得承诺效果。60字内。"},
          {"role":"user","content":"\n".join(lines)}]
    txt,u = llm(msgs, max_tokens=700)
    return {"anomaly":txt,"usage":[u],
            "trace":[{"node":"detect","usage":u,"anomaly_head":txt[:60]}]}

def node_route(s:State):
    need = ("异常" in s["anomaly"]) or ("关注" in s["anomaly"])
    return {"need_confirm":need,
            "trace":[{"node":"route","need_confirm":need}]}

def route_choice(s:State):
    return "diagnose" if s.get("need_confirm") else "final"

def node_diagnose(s:State):
    msgs=[{"role":"system","content":"基于异常判断给一条可执行建议。不得承诺效果，"
           "不得说100%准确。80字内。"},
          {"role":"user","content":s["anomaly"]}]
    txt,u = llm(msgs, max_tokens=700)
    return {"diagnosis":txt,"usage":[u],
            "trace":[{"node":"diagnose","usage":u}]}

def node_confirm(s:State):
    # 人工确认节点：不可撤销动作（对外发报告）必须人批
    approved = os.environ.get("E_HUMAN_APPROVED","0")=="1"
    return {"human_approved":approved,
            "trace":[{"node":"confirm","approved":approved,"mode":"env-gate"}]}

def node_final(s:State):
    diag = s.get("diagnosis","")
    if not diag:
        out = "【无异常·无需确认】"+s.get("anomaly","")
    else:
        out = ("【已批准】" if s.get("human_approved") else "【待人工确认】")+diag
    return {"final":out,"trace":[{"node":"final","len":len(out)}]}

def build():
    g=StateGraph(State)
    g.add_node("ingest",node_ingest)
    g.add_node("detect",node_detect)
    g.add_node("route",node_route)
    g.add_node("diagnose",node_diagnose)
    g.add_node("confirm",node_confirm)
    g.add_node("final",node_final)
    g.set_entry_point("ingest")
    g.add_edge("ingest","detect")
    g.add_edge("detect","route")
    g.add_conditional_edges("route", route_choice, {"diagnose":"diagnose","final":"final"})
    g.add_edge("diagnose","confirm")
    g.add_edge("confirm","final")
    g.add_edge("final",END)
    return g.compile()

if __name__=="__main__":
    app=build()
    r=app.invoke({"trace":[],"usage":[]})
    payload={"week":r["week"],"metrics":r["metrics"],"anomaly":r["anomaly"],
             "diagnosis":r.get("diagnosis",""),"final":r["final"],
             "trace":r["trace"],"usage":r["usage"],
             "cost_total":round(sum(u["cost_cny"] for u in r["usage"]),8)}
    fn=OUT/"e_run_1.json"
    json.dump(payload,open(fn,"w",encoding="utf-8"),ensure_ascii=False,indent=2)
    print("saved",fn.name,"nodes",[t["node"] for t in r["trace"]])
    print("tokens",[u["total_tokens"] for u in r["usage"]],"cost",payload["cost_total"])
