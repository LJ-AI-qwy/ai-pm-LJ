"""项目 E 阶段2 · MCP Server（stdio, JSON-RPC 2.0）
暴露三个工具，数据从 C 的三 CSV 真实派生，不造数。
"""
import csv, json, asyncio
from pathlib import Path
from collections import defaultdict
from mcp.server.mcpserver import MCPServer

REF = Path(__file__).resolve().parent.parent / ".项目C_最小闭环.ref"
server = MCPServer("adops-data", version="0.1.0",
                   description="AdOps 投放数据 MCP 工具（真实 CSV 派生）")

def rows():
    return list(csv.DictReader(open(REF/"delivery_detail.csv",encoding="utf-8")))

@server.tool(name="get_channel_metrics", description="取指定周的渠道聚合指标（触达/线索/成交/成本/CPL）")
def get_channel_metrics(week: str) -> str:
    agg=defaultdict(lambda:{"reach":0,"leads":0,"deals":0,"cost":0.0,"rows":0})
    for r in rows():
        if r["week_start"]!=week: continue
        a=agg[r["channel"]]; a["rows"]+=1
        for k in ("reach","leads","deals"): a[k]+=int(float(r[k] or 0))
        a["cost"]+=float(r["cost"] or 0)
    out={k:{**v,"cpl":round(v["cost"]/v["leads"],2) if v["leads"] else None} for k,v in agg.items()}
    return json.dumps({"week":week,"channels":out},ensure_ascii=False)

@server.tool(name="get_budget_status", description="取预算执行状态（预算/花费/执行率）")
def get_budget_status(week: str) -> str:
    out=[]
    for r in csv.DictReader(open(REF/"channel_budget.csv",encoding="utf-8")):
        if r["week_start"]!=week: continue
        out.append({"channel":r["channel"],"budget":float(r["budget"]),
                    "spent":float(r["spent"]),"spend_rate":float(r["spend_rate"]),
                    "variance_flag":r["variance_flag"]})
    return json.dumps({"week":week,"budgets":out},ensure_ascii=False)

@server.tool(name="flag_low_volume", description="标出低量渠道（线索数低于阈值），返回置信度分级")
def flag_low_volume(week: str, threshold: int = 30) -> str:
    agg=defaultdict(int)
    for r in rows():
        if r["week_start"]==week: agg[r["channel"]]+=int(float(r["leads"] or 0))
    flagged=[{"channel":k,"leads":v,"confidence":"low","reason":f"leads<{threshold}"}
             for k,v in agg.items() if v<threshold]
    return json.dumps({"week":week,"threshold":threshold,"flagged":flagged},ensure_ascii=False)

if __name__=="__main__":
    asyncio.run(server.run_stdio_async())
