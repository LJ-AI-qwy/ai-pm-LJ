"""项目 E 阶段2 · MCP Client（stdio）"""
import asyncio, json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pathlib import Path

SERVER = str(Path(__file__).with_name("e_mcp_server.py"))

async def call_tools(week="2026-11-16"):
    params=StdioServerParameters(command="python",args=[SERVER])
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as sess:
            await sess.initialize()
            tools=await sess.list_tools()
            names=[t.name for t in tools.tools]
            results={}
            for name,args in [("get_channel_metrics",{"week":week}),
                              ("get_budget_status",{"week":week}),
                              ("flag_low_volume",{"week":week,"threshold":30})]:
                if name not in names: raise RuntimeError("MCP 缺工具 "+name)
                r=await sess.call_tool(name,args)
                txt="".join(getattr(c,"text","") for c in r.content)
                results[name]=json.loads(txt)
            return names,results

if __name__=="__main__":
    names,res=asyncio.run(call_tools())
    print("MCP tools",names)
    for k,v in res.items(): print(k,"->",json.dumps(v,ensure_ascii=False)[:160])
