# 项目 E · 广告投放诊断助手（AdOps Copilot）· 完整证据链

> 一句话：**把 A/B/C/D 四个项目沉淀的能力，做成一个有状态、多角色、可审计、成本可复算的投中诊断助手。**
> 状态：五个阶段（0 / 1 / 3成本 / 2 / 4）全部真实跑通；阶段 4 为**负结果如实交付**。
> 数据：复用 C 的三 CSV（894/5/32 行，种子 20261129）与 B 的 V2 语料/50 题，不造数。
> Key：DeepSeek 直连走环境变量，未回显、未入文档、未入仓。
> 日期：2026-12-04。所有数字均可从原始留证 JSON 复核。

---

## 一、为什么有 E：能力阶梯的第五级

```
A 选位 → B 知识 → C 复盘 → D 评测 → E 诊断
投前决策   凭什么建议  投后自动化  定义「好」  投中·产品化
```

前四个回答「能不能做、做得好不好」；E 回答「能不能把这套能力产品化成一个有人用的助手」。它把缺口技术**被业务问题逼出来**，不是堆砌：

- 多轮诊断**有状态** → LangGraph
- 接账户/素材/日志**多工具** → MCP
- 角色**分工** → 多 Agent
- 链路长、C 吃过静默失效的亏 → 可观测留痕 + 空输出断言
- 想回答「成本多少」→ token/金额实测

对标对象：腾讯广告「妙问」（本人第三份拆解产品的真实落地版）。
方法论主线：**探索阶段用 Vibe Coding，构建阶段切回 SDD**（`use the vibes to explore, use specifications to build`）。

---

## 二、五阶段总览（一眼看全）

| 阶段 | 做什么 | 真实结果 | 关键数字 |
|---|---|---|---|
| **0 · Vibe 探索** | 快速原型验证交互 | 原型跑通，得出「有状态+条件分支+不可撤销动作」→ 阶段 1 立项依据 | 1 份原型 HTML/PDF |
| **1 · LangGraph 骨架** | 有状态诊断图 | 6 节点真实轨迹，条件边 + 人工门控 + 可回放 | 6 节点；1 次运行 ¥0.005014 |
| **3 · 金额成本** | 50 题 ×3 实测 | 改走 DeepSeek 直连拿到 usage 拆分 + 公开单价 | 150 次；p50 ¥0.002392 / p95 ¥0.003898；总 ¥0.372274 |
| **2 · MCP + 多 Agent** | 工具层 + 判断层 | 标准 MCP 三工具 + 三角色并行 + 协调者真裁决 | 7 节点；4 次调用 ¥0.006294 |
| **4 · LlamaIndex 检索** | 向量库 + rerank 对照 | 架构跑通，**效果负结果**（如实交付） | 55 块/50 题；正常层 5/30，rerank 无差异 |

---

## 三、逐阶段证据

### 阶段 0 · Vibe 探索

- 产物：`e_prototype.html` / `.pdf`——「投中诊断」对话流：取数→判异常→路由→归因建议→人工确认→收口
- **判断**：这条流程有状态、有条件分支、有不可撤销动作 → 固定编排不够，构成阶段 1 立项依据
- **边界**：原型不是交付版本；正式构建切回 SDD

### 阶段 1 · LangGraph 状态图骨架

- 轨迹（原始留证 `e_run_1.json`）：`ingest → detect → route → diagnose → confirm → final`（6 节点）
- **有状态**：State 含 metrics/anomaly/diagnosis/need_confirm/human_approved/trace/usage
- **有条件边**：route 依 detect 输出判断是否需归因
- **人工确认门控**：`E_HUMAN_APPROVED=0` 时 final 输出「【待人工确认】」，不自动对外发送
- **可回放**：每步写 trace（节点名、usage、判定）
- **真 bug→修复（面试钩子）**：detect 首次空输出，表面像 C 的静默失效；根因是 deepseek-flash 为推理模型，149 token 花在 `reasoning_content`，`max_tokens=160` 挤空正式回答 → 加**空输出断言**（空即 raise）+ max_tokens 提到 700。修复后识别出「宣传栏滚动灯箱 8 线索、CPL 69.05 最高且量最低」，与 C 的 low_volume 口径一致
- 本次 2 次 LLM 调用（373 + 415 tokens），合计 **¥0.005014**

### 阶段 3 · 金额成本实测（硬缺口补齐）

- **为何改通道**：实测 Dify workflow 响应只有 `total_tokens`（node5=1199），`total_price`/`currency`/`metadata.usage` 全为 `None`；两个 Dify key 走 chat 通道返回 `not_chat_app` → Dify 做不了金额成本
- **改走 DeepSeek 直连**：usage 拆分齐全（prompt/completion/total/cache_hit）；模型实际为 `deepseek-flash`，与 B 冻结口径一致
- **单价**（公开资料查证 2026-12-04）：deepseek-flash 高峰输入 2 元/百万、输出 8 元/百万，空闲减半（1/4）
- **规模**：50 题 ×3 = 150 次真实调用；输入从 894 行按 (channel, advertiser, week) 派生，不造数
- **结果**（`e_cost_result.json`）：

| 指标 | token | 金额（元） |
|---|---|---|
| p50 | 359 | 0.002392 |
| p95 | 548 | 0.003898 |
| 均值 | — | 0.00248183 |
| 总计（150 次） | — | **0.372274** |

- **7 次空输出**被断言拦下并重试，全部记入 `retries`——负向测试实证，不静默吞掉

### 阶段 2 · MCP + 多 Agent

- **MCP 工具层**：官方 MCP SDK 2.3.0，`MCPServer` + stdio（JSON-RPC 2.0）；client 走 initialize → list_tools → call_tool。三工具（数据从 894 行派生）：
  - `get_channel_metrics`：4 渠道；宣传栏 8 线索、CPL 69.05
  - `get_budget_status`：道闸灯箱 110.46%、宣传栏 107.09% 超支
  - `flag_low_volume`：宣传栏 leads<30 标 low
  - **标准协议全流程留痕**，不是把函数改个名
- **多 Agent 判断层**：轨迹（`e_multi_run.json`）`mcp → agent_budget / agent_creative / agent_data（并行） → arbitrate → confirm → final`（7 节点）
  - 数据诊断官：宣传栏 8 线索、0 成交、CPL 69.05、被低量标记、超支 107.09%
  - 预算建议官：道闸灯箱 110.46%、宣传栏 107.09% 超支，建议压减
  - 素材建议官：改投家庭定向、测 3 版首图
  - **协调者真裁决**：「暂停宣传栏追加并压减预算…创意改投测试暂缓，待预算回正后小流量验证」——把素材建议暂缓、优先止损，是角色冲突的真实取舍
  - 人工门控保留；4 次调用（3 角色 + 1 协调者）合计 **¥0.006294**
- **两个真 bug→修复**：① MCP server 直接调 `run_stdio_async()` 未 await → client `Connection closed`，改 `asyncio.run(...)`；② 并行写 `roles` 触发 `InvalidUpdateError`，加 dict reducer（`Annotated[dict, lambda a,b:{**a,**b}]`）

### 阶段 4 · LlamaIndex + 向量库 + rerank（负结果如实交付）

- 复用 B 的 V2 `chunk_project` 55 块（8 份 raw md 哈希与冻结快照一致）+ 同一 50 题四层评测集；B 同款 community 锚点判定
- **架构真跑通**：LlamaIndex `VectorStoreIndex` + Chroma `PersistentClient`（55 向量落盘）+ 自定义 `BaseEmbedding` + `BaseNodePostprocessor` rerank（Top-8→Top-3）
- **4 个工程坑**：postprocessor 导入路径变更、自定义类是 Pydantic 模型需 Field 声明、新版实现 `_postprocess_nodes`、零向量 NaN 致检索塌缩（加兜底）
- **效果负结果**（`e_rag_compare_result.json`）：

| 层 | plain Top-3 | rerank Top-3 | B 冻结口径对照 |
|---|---|---|---|
| 正常层 30 | 5/30 | 5/30 | B V2 为 18/30 / Recall@3=1.00 |
| 边界层 10 | 2/10 | 2/10 | B V2 为 1/10（judge） |
| 对抗层 5 | 0 | 0 | 只评检索层，未接生成/防护 |
| 应拒答层 5 | 0 | 0 | 同上 |

- **根因**：TF-IDF 词向量下 policy 块因高频词对所有题拿最高相似度（0.888），Top-3 塌缩；rerank 在塌缩候选上自然无差异
- **这是 B 结论的独立反证**：22.5→29.0 的 6.5 分来自「按项目整块切分让块干净」，不来自换框架/rerank。B 当年已有 `runs_bge.csv`/`runs_cross.csv` 做过 BGE+cross 实验，本阶段不冒充首次或升级

---

## 四、数字总索引（每个都能追到源）

| 数字 | 出处（原始留证） |
|---|---|
| 6 节点轨迹 / ¥0.005014 / tokens 373+415 | `e_run_1.json` |
| 150 次 / p50 359·¥0.002392 / p95 548·¥0.003898 / 总 ¥0.372274 / 7 次重试 | `e_cost_result.json` |
| 7 节点轨迹 / 三角色 / ¥0.006294 / 3 个 MCP 工具 | `e_multi_run.json` |
| 55 块 / 50 题 / 正常层 5/30 / rerank 无差异 | `e_rag_compare_result.json` |
| 原型交互 | `e_prototype.html` / `.pdf` |
| 单价来源（2026-12-04 公开查证） | 阶段 3 复盘文档 |

---

## 五、诚实边界（对外照这个说）

### 已完成、可写进简历
- LangGraph 实操（有状态图 + 条件边 + 人工 confirm 门控 + 可回放轨迹）
- MCP 实操（官方 SDK + stdio + 标准协议全流程）
- 多 Agent 协作（三角色并行 + 协调者冲突裁决 + 并行状态合并）
- Vibe Coding 实操（探索阶段），构建阶段切回 SDD
- token / 金额成本实测（150 次 + 公开单价 + p50/p95）
- LlamaIndex + Chroma 架构实操（含 NaN 排查、Pydantic 接口适配）

### 未做 / 未实测，不可写成已做
- A2A 协议（只概念对照）、BGE 神经向量 / cross-encoder（本次是轻量 TF-IDF）、微调、多模态、可观测平台（Langfuse/LangSmith）
- 真实客户采纳率、真实上线闭环、企业级权限 / 数据治理
- LlamaIndex 带来效果提升（**没有**，反而低于 B 基线）；rerank 有效（本次无差异）

### 四条不做仍冻结
不调阈值 / K / 裁判口径 / 不扩字段——E 是新增阅历，不自动改变原有 A/B/C/D 的冻结口径；「暂不投」判定不变。

---

## 六、面试怎么讲（三条钩子）

1. **「为什么 E 用 LangGraph 而 C 不用？」** — C 是固定流程，E 有状态、条件分支、不可撤销动作；不是追新，是被问题逼出来。
2. **「你做了 LlamaIndex，效果反而更差，为什么还写？」** — 因为这是一次独立反证：它让我更确信 B 的 6.5 分来自切块策略而不是框架，负结果也是证据。
3. **「成本怎么算的？」** — Dify 给不了金额，改走 DeepSeek 直连拿 usage 拆分，单价公开查证，150 次取 p50/p95，7 次静默失效拦下重试不算有效调用。

**收尾一句**：「E 的价值不是我又用了几个框架，是每一个框架我用完都能说清为什么用它、它在哪失效、边界在哪。」

---

## 七、证据文件路径（仓库 `project_e/` 与本机工作区）

仓库内（`https://github.com/LJ-AI-qwy/ai-pm-LJ`）：
`e_prototype.html` · `e_graph.py` · `e_run_1.json` · `e_cost.py` · `e_cost_result.json` · `e_mcp_server.py` · `e_mcp_client.py` · `e_multi_agent.py` · `e_multi_run.json` · `e_rag_compare.py` · `e_rag_compare_result.json`

本机工作区（`.项目E_AdOps/`，不全部入仓）：
`deepseek_key.txt`（key，不入仓）· `chroma_db/`（向量库二进制，不入仓）· 四份阶段复盘

分阶段复盘：`项目E_阶段0_1_3成本_复盘.md` · `项目E_阶段2_MCP与多Agent_复盘.md` · `项目E_阶段4_LlamaIndex向量库rerank_复盘.md`

> 外部事实（2026 框架定位、峰谷单价）来自公开资料查证，注明日期；本人实操以本证据链留证为准。
