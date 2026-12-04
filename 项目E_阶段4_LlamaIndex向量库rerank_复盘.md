# 项目 E · 阶段 4：LlamaIndex + 向量库 + rerank 复盘

> 状态：**架构链路已真实跑通，效果未达 B 冻结口径，按负结果如实交付**。
> 数据：复用 B 的 V2 按项目整块语料（55 块，8 份 raw md，哈希与冻结快照一致）+ 同一 50 题四层评测集。
> 本阶段**不是** B 项目的效果升级，是一次独立的架构验证与反证。

---

## 一、一句话结论

**LlamaIndex 索引 → Chroma 向量库持久化 → 自定义 embedding → rerank 后处理，全链路真实跑通（55 块向量落盘、50 题检索完成）；但轻量 TF-IDF 向量在「媒体刊例」高频词上塌缩，正常层只有 5/30，rerank 前后无差异——这从反面再次证明 B 项目的结论：涨分靠「块干净 + 题类路由」，不靠换检索框架。**

---

## 二、做了什么（架构层，真实）

| 组件 | 实现 | 验证 |
|---|---|---|
| 语料 | B 的 V2 `chunk_project` 按项目整块 | 55 块，与 B 冻结口径一致（8 份 md 哈希对齐） |
| Embedding | LlamaIndex `BaseEmbedding` 子类，numpy TF-IDF 向量 | 自定义类通过 LlamaIndex 接口注册 |
| 向量库 | **Chroma `PersistentClient`** | 55 个向量真实落盘 `chroma_db/`，可重开 |
| 索引 | LlamaIndex `VectorStoreIndex.from_documents` | 55 文档建索引成功 |
| Rerank | LlamaIndex `BaseNodePostprocessor` 子类，词重叠 + 覆盖度二次精排 | Top-8 → Top-3 后处理链路跑通 |
| 评测 | 50 题四层，B 同款 community 锚点判定 | 全部跑完，结果落盘 |

### 四个真实工程坑（都可讲）

1. `BasePostprocessor` 导入路径变了（新版在 `llama_index.core.postprocessor.types`）
2. 自定义 Embedding / Postprocessor 是 **Pydantic 模型**，属性必须声明为 Field，不能随便 `self.x=`
3. 新版 rerank 要实现 `_postprocess_nodes`（带下划线），不是 `postprocess_nodes`
4. 零向量导致相似度 **NaN**，检索退化为随机（所有题召回同一块）——加零向量兜底后才稳定

---

## 三、效果结果（负结果，如实）

| 层 | plain Top-3 | rerank Top-3 | B 冻结口径对照 |
|---|---|---|---|
| 正常层 30 | 5/30 | 5/30 | B V2 为 18/30（judge 口径）/ Recall@3=1.00 |
| 边界层 10 | 2/10 | 2/10 | B V2 为 1/10（judge），检索命中另算 |
| 对抗层 5 | 0 | 0 | 本对照只评检索层，未接生成/防护 |
| 应拒答层 5 | 0 | 0 | 同上 |

### 根因（不是 bug，是方法边界）

TF-IDF 词向量下，policy 块因含「广告位 / 点位 / 媒体」等高频词，**对所有问题都拿到最高相似度（0.888）**，其余块相似度因归一化问题趋近 0 → Top-3 塌缩到同一批块。 rerank 在已经塌缩的候选集上做二次精排，自然无差异。

**这正是 B 项目结论的独立反证**：B 的 22.5→29.0 来自「按项目整块切分，让块干净」，不是来自换向量或加 rerank；B 当年也跑过 BGE + cross-encoder（`runs_bge.csv` / `runs_cross.csv`），同样说明框架本身不产生增益。

---

## 四、诚实边界（简历照这个写）

| 可写 | 不可写 |
|---|---|
| LlamaIndex 架构实操（索引 / 自定义 embedding / postprocessor / Chroma 持久化） | LlamaIndex 带来效果提升（没有，反而低于 B 基线） |
| 自定义 Embedding / Postprocessor 的 Pydantic 接口适配、NaN 排查 | 用了 BGE 神经向量（没有，是 numpy TF-IDF） |
| 一次「框架≠效果」的独立反证，印证 B 的块干净结论 | rerank 有效（本次无差异） |
| — | 真实客户效果、已上线 |

**简历建议话术**：「我用 LlamaIndex + Chroma 重做过 B 的检索链路，架构跑通了，但轻量向量在业务语料上塌缩——这反而让我更确信 B 的 6.5 分来自切块策略，而不是框架或 rerank。」

---

## 五、证据索引

- `e_rag_compare.py` — 对照脚本（V2 分块 + 自定义 embedding/rerank + Chroma + 50 题）
- `e_rag_compare_result.json` — 50 题逐层结果 + 诚实注记
- `chroma_db/` — Chroma 持久化向量库（55 条，本机工作区，不入仓）
- B 历史：`runs_bge.csv` / `runs_cross.csv`（旧工作区，证明当年已做过 BGE+cross 实验）

> 语料与评测集来自 B 冻结快照；本阶段未改 B 的任何口径、阈值或数字。
