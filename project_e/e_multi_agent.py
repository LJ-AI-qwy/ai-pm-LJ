"""项目 E 阶段2 · 多 Agent 协作（3 角色 + 协调者裁决）
在阶段1 LangGraph 骨架上扩展：MCP 取数 → 三角色并行判断 → 协调者裁决 → 人工确认 → 收口。
纪律：数字来自 MCP 真实工具；LLM 只做判断；每步 handoff 留痕；不可撤销动作人工门控。
Key 走环境变量 DEEPSEEK_API_KEY，不写入脚本。
"""
import os,json,asyncio
from pathlib import Path
from datetime import datetime
from typing import TypedDict,Annotated
from langgraph.graph import StateGraph,END
import urllib.request
from e_mcp_client import call_tools

OUT=Path(__file__).resolve().parent
PRICE={"peak":{"in":2.0,"out":8.0},"offpeak":{"in":1.0,"out":4.0}}
PEAK_H={9,10,11,14,15,16,17}
def band(): return "peak" if datetime.now().hour in PEAK_H else "offpeak"

def llm(messages,max_tokens=700):
    key=os.environ["DEEPSEEK_API_KEY"]
    body=json.dumps({"model":"deepseek-flash","messages":messages,
                     "max_tokens":max_tokens,"stream":False}).encode()
    req=urllib.request.Request("https://api.deepseek.com/v1/chat/completions",
                               data=body,method="POST")
    req.add_header("Authorization","Bearer "+key)
    req.add_header("Content-Type","application/json")
    with urllib.request.urlopen(req,timeout=90) as r:
        j=json.loads(r.read().decode("utf8","ignore"))
    content=str(j["choices"][0]["message"]["content"] or "").strip()
    if not content: raise RuntimeError("静默失效：空 content")
    u=j["usage"]; b=band(); p=PRICE[b]
    cost=(u["prompt_tokens"]*p["in"]+u["completion_tokens"]*p["out"])/1e6
    return content,{"band":b,"pt":u["prompt_tokens"],"ct":u["completion_tokens"],
                    "tt":u["total_tokens"],"cost":round(cost,8)}

class State(TypedDict):
    week:str
    mcp_tools:list
    mcp_data:dict
    roles:Annotated[dict,lambda a,b:{**a,**b}]
    arbitration:str
    approved:bool
    final:str
    trace:Annotated[list,lambda a,b:a+b]
    usage:Annotated[list,lambda a,b:a+b]

def node_mcp(s:State):
    names,res=asyncio.run(call_tools(s["week"]))
    return {"mcp_tools":names,"mcp_data":res,
            "trace":[{"node":"mcp","tools":names,
                      "channels":len(res["get_channel_metrics"]["channels"])}]}

ROLE_SPEC={
 "data":"数据诊断官：只依据渠道指标与低量标记，指出最需关注的渠道及理由，80字内。",
 "creative":"素材建议官：只从素材/定向角度给一条可执行建议，不改预算，60字内。",
 "budget":"预算建议官：只依据预算执行率给一条预算侧建议，不改素材，60字内。",
}

def make_role(role):
    def f(s:State):
        facts=json.dumps(s["mcp_data"],ensure_ascii=False)[:1200]
        txt,u=llm([{"role":"system","content":ROLE_SPEC[role]},
                   {"role":"user","content":facts}],max_tokens=700)
        return {"roles":{role:txt},"usage":[{"role":role,**u}],
                "trace":[{"node":"agent_"+role,"out":txt[:90],"usage":u}]}
    return f

def node_arbitrate(s:State):
    roles=s.get("roles",{})
    summary="\n".join(f"{k}: {v}" for k,v in roles.items())
    txt,u=llm([{"role":"system","content":"你是协调者。综合三方建议裁决出一条最终执行建议，"
                "说明取舍理由。不得承诺效果，不得说100%准确。100字内。"},
               {"role":"user","content":summary}],max_tokens=700)
    return {"arbitration":txt,"usage":[{"role":"arbiter",**u}],
            "trace":[{"node":"arbitrate","out":txt[:120],"usage":u,
                      "inputs":list(roles.keys())}]}

def node_confirm(s:State):
    ok=os.environ.get("E_HUMAN_APPROVED","0")=="1"
    return {"approved":ok,"trace":[{"node":"confirm","approved":ok,"mode":"env-gate"}]}

def node_final(s:State):
    a=s.get("arbitration","")
    out=("【已批准·多Agent裁决】" if s.get("approved") else "【待人工确认·多Agent裁决】")+a
    return {"final":out,"trace":[{"node":"final","len":len(out)}]}

def build():
    g=StateGraph(State)
    g.add_node("mcp",node_mcp)
    for r in ROLE_SPEC: g.add_node("agent_"+r,make_role(r))
    g.add_node("arbitrate",node_arbitrate)
    g.add_node("confirm",node_confirm)
    g.add_node("final",node_final)
    g.set_entry_point("mcp")
    for r in ROLE_SPEC: g.add_edge("mcp","agent_"+r)
    for r in ROLE_SPEC: g.add_edge("agent_"+r,"arbitrate")
    g.add_edge("arbitrate","confirm")
    g.add_edge("confirm","final")
    g.add_edge("final",END)
    return g.compile()

if __name__=="__main__":
    app=build()
    r=app.invoke({"week":"2026-11-16","trace":[],"usage":[]})
    out={"week":r["week"],"mcp_tools":r["mcp_tools"],"roles":r["roles"],
         "arbitration":r["arbitration"],"final":r["final"],
         "trace":r["trace"],"usage":r["usage"],
         "cost_total":round(sum(u["cost"] for u in r["usage"]),8)}
    fn=OUT/"e_multi_run.json"
    json.dump(out,open(fn,"w",encoding="utf-8"),ensure_ascii=False,indent=2)
    print("saved",fn.name)
    print("nodes",[t["node"] for t in r["trace"]])
    print("roles",list(r["roles"].keys()),"cost",out["cost_total"])
