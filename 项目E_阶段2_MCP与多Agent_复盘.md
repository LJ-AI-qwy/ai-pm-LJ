# 项目 E · 阶段 2：MCP 与多 Agent 协作复盘

> 状态：**阶段 2 已真实跑通**，在阶段 1 的 LangGraph 骨架上扩展，非另起炉灶。
> 数据：MCP 工具从 C 的三 CSV 真实派生，不造数。
> Key：DeepSeek 直连走环境变量，未回显、未入文档、未入仓。

---

## 一、一句话结论

**阶段 2 把「固定编排」升级成「有状态 + 多角色 + 工具互联」：MCP 做工具层、三 Agent 并行做判断、协调者做冲突裁决、人工确认做不可撤销动作的刹车——第一次真正实操了之前只在问答卡里写「了解边界」的 MCP 与多 Agent。**

---

## 二、MCP 接入（工具层）

- Server：`e_mcp_server.py`，基于官方 MCP SDK 2.3.0，`MCPServer` + stdio transport（JSON-RPC 2.0）
- Client：`e_mcp_client.py`，`ClientSession` + `stdio_client`，initialize → list_tools → call_tool
- 三个真实工具（数据从 894 行 CSV 派生）：

| 工具 | 返回 | 本次实测 |
|---|---|---|
| `get_channel_metrics(week)` | 渠道聚合：reach/leads/deals/cost/CPL | 4 渠道；宣传栏 8 线索、CPL 69.05 |
| `get_budget_status(week)` | 预算/花费/执行率/超支标记 | 道闸灯箱 110.46%、宣传栏 107.09% 超支 |
| `flag_low_volume(week, threshold)` | 低量渠道 + 置信度分级 | 宣传栏 leads<30 被标记 low |

- **与「把接口包装成 MCP」的区别**：这里是标准 MCP 协议（initialize/list_tools/call_tool 全流程留痕），不是把函数改个名。轨迹里记录了 `mcp_tools` 列表和调用结果摘要。

### 一个真 bug（可讲）

首版 server 直接调 `server.run_stdio_async()`，没 await → 协程未执行、进程退出，client 报 `Connection closed`。修复：`asyncio.run(server.run_stdio_async())`。这是异步 API 的真实坑，不是概念。

---

## 三、多 Agent 协作（判断层）

- 图：`e_multi_agent.py`；轨迹：`e_multi_run.json`
- 真实节点顺序：`mcp → agent_budget / agent_creative / agent_data（并行） → arbitrate → confirm → final`

### 三角色（并行，各司其职）

| 角色 | 本次真实输出（节选） |
|---|---|
| 数据诊断官 | 「宣传栏滚动灯箱仅 8 条线索、0 成交，CPL 69.05 最高，被低量标记，且预算超支 107.09%」 |
| 预算建议官 | 「道闸灯箱 110.46%、宣传栏 107.09% 已超支，建议暂停追加并压减」 |
| 素材建议官 | 「宣传栏改投高意向家庭定向，素材突出限时到店礼，先测 3 版首图，满 30 线索再判」 |

### 协调者裁决（真取舍，不是拼接）

> 「暂停宣传栏追加并压减预算，道闸灯箱同步压减，道闸控速回归预算。理由：低量零成交、最高 CPL 叠加超支，优先止损；**创意改投测试暂缓**，待预算回正后再小流量验证。」

—— 把素材官的「改投测试」**暂缓**，优先预算官的「止损」，这是角色冲突的真实裁决。

### 人工确认门控（保留）

`E_HUMAN_APPROVED=0` 时，final 输出「【待人工确认·多Agent裁决】」，不自动对外发送。不可撤销动作仍由人批。

### 一个真 bug（可讲）

并行三角色同时写 `roles` 字段，LangGraph 的 last-value 通道抛 `InvalidUpdateError: Can receive only one value per step`。修复：给 `roles` 加 dict reducer（`Annotated[dict, lambda a,b:{**a,**b}]`）。这是多 Agent 并行状态合并的真实工程问题。

---

## 四、成本（延续阶段 3 口径）

- 本次 4 次 LLM 调用（3 角色 + 1 协调者），usage 全部留痕，合计 **¥0.006294**
- 单价口径同上：deepseek-flash 高峰 in 2 / out 8 元每百万，查证 2026-12-04
- 阶段 3 的 50×3 实测仍是主成本证据；本轮是增量验证

---

## 五、边界（诚实清单）

| 已闭合 | 未做 / 未实测 |
|---|---|
| MCP 标准协议接入（3 工具） | A2A 协议（只概念对照） |
| 三 Agent 并行 + 协调者裁决 + handoff 留痕 | LlamaIndex / 向量库 / rerank |
| 人工确认门控保留 | 真实客户采纳率、真实上线 |
| 2 个真实 bug 与修复 | 企业级权限 / 数据治理 |

**简历可写**：MCP 实操（官方 SDK + stdio）、多 Agent 协作（角色分工 + 冲突裁决）、并行状态合并、异步 server 调试。
**简历不可写**：A2A 已做、LlamaIndex/向量库已做、真实客户采纳率、已上线、企业级权限。

---

## 六、与 SDD 叙事的关系

「阶段 2 的多 Agent 不是搭个 swarm 让它自己跑——我先定工具契约（MCP 的 3 个 tool + Schema）、再定角色边界（三个 system prompt 各管一段）、再定裁决规则和人工门控，最后才让它们并行。意图先固化成可评审的契约，Agent 才上场——这就是规格驱动在 Multi-Agent 场景的用法。」

---

## 七、证据索引

- `e_mcp_server.py` / `e_mcp_client.py` — MCP 服务端与客户端（标准协议全流程）
- `e_multi_agent.py` — 多 Agent 状态图源码（含 roles reducer、人工门控、峰谷单价）
- `e_multi_run.json` — 7 节点真实轨迹 + 三角色输出 + 裁决 + 4 次 usage
- 阶段 0/1/3 证据见 `项目E_阶段0_1_3成本_复盘.md`

> API Key 不随任何产物入仓；本报告不含 key 值。
