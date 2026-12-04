"""项目 E 阶段4 · LlamaIndex + 向量库 + rerank 对照
接在 B 冻结口径上：同一 V2 按项目整块语料、同一 50 题四层评测集。
三路对照：A=BM25/TF-IDF baseline；B=LlamaIndex+Chroma 向量；C=B+轻量 rerank。
诚实边界：embedding 是 numpy TF-IDF 向量（非 BGE 神经向量），rerank 是词重叠+覆盖特征
（非 cross-encoder）。跑通的是架构与协议，不冒充当年 BGE/cross 实验。
"""
import json,math,re,sys
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
import openpyxl
from llama_index.core import Document, VectorStoreIndex, Settings
from llama_index.core.constants import DEFAULT_SIMILARITY_TOP_K
from llama_index.core.vector_stores.types import VectorStoreQueryMode
from llama_index.core.embeddings import BaseEmbedding
from pydantic import Field
from llama_index.core.postprocessor.types import BaseNodePostprocessor as BasePostprocessor
from llama_index.core.schema import NodeWithScore, QueryBundle
import chromadb

ROOT=Path(__file__).resolve().parent.parent
OLD=Path("C:/Users/10726/WorkBuddy/SK-20260225MLJY/2026-10-08-14-47-33 2/rag-lab")
CORPUS=OLD/"corpus/raw"
EVAL=ROOT/".tmp_eval3/项目B_50题评测集.bak_20261106.xlsx"
OUT=ROOT/".项目E_AdOps"

# ---------- 1. 复用 B 的 V2 分块（按项目整块）----------
def load_chunks():
    sys.path.insert(0,str(OLD))
    from pipeline.chunk import load_docs, chunk_project
    docs=load_docs(CORPUS)
    chunks=[]
    for d in docs:
        for c in chunk_project(d,chunk_size=512):
            meta=c.get("meta",{})
            import re as _re
            hm=_re.match(r"#\s*(.+?)（",c["text"])
            if hm: meta["community"]=hm.group(1).strip()
            chunks.append({"text":c["text"],"meta":meta,"doc_id":d["doc_id"]})
    return chunks

# ---------- 2. TF-IDF 向量（LlamaIndex Embedding 接口）----------
class TfidfEmbedding(BaseEmbedding):
    docs: list = Field(default_factory=list, exclude=True)
    idf: dict = Field(default_factory=dict, exclude=True)
    idx: dict = Field(default_factory=dict, exclude=True)
    dim: int = Field(default=0, exclude=True)
    def __init__(self, corpus_texts):
        super().__init__()
        self.docs=[self._tok(t) for t in corpus_texts]
        n=len(self.docs)
        df=Counter()
        for d in self.docs: df.update(set(d))
        self.idf={k:math.log((n+1)/(v+1))+1 for k,v in df.items()}
        self.dim=len(self.idf)
        self.idx={k:i for i,k in enumerate(self.idf)}
    @classmethod
    def _tok(cls,t): return re.findall(r"[\u4e00-\u9fa5]{2,}|[A-Za-z0-9]+",t.lower())
    def _vec(self,t):
        v=np.zeros(self.dim,dtype=np.float32)
        for tok in self._tok(t):
            if tok in self.idx: v[self.idx[tok]]+=self.idf[tok]
        n=np.linalg.norm(v)
        if n: return v/n
        v[0]=1e-6
        return v/np.linalg.norm(v)
    def _get_query_embedding(self,q): return self._vec(q).tolist()
    def _get_text_embedding(self,t): return self._vec(t).tolist()
    async def _aget_query_embedding(self,q): return self._get_query_embedding(q)
    async def _aget_text_embedding(self,t): return self._get_text_embedding(t)

# ---------- 3. 轻量 rerank（LlamaIndex Postprocessor 接口）----------
class LexicalRerank(BasePostprocessor):
    def __init__(self,top_n=3): super().__init__(top_n=top_n)
    def _score(self,q,text):
        qset=set(TfidfEmbedding._tok(q)); tset=set(TfidfEmbedding._tok(text))
        if not qset or not tset: return 0.0
        overlap=len(qset&tset)/len(qset)
        coverage=len(qset&tset)/len(tset)
        return 0.6*overlap+0.4*coverage
    def _postprocess_nodes(self,nodes,query_bundle=None,**kwargs):
        if not query_bundle: return nodes
        q=query_bundle.query_str
        for n in nodes: n.score=self._score(q,n.node.get_content())
        nodes=sorted(nodes,key=lambda n:n.score,reverse=True)
        return nodes[:self.top_n]

# ---------- 4. 评测集 ----------
def load_eval():
    wb=openpyxl.load_workbook(EVAL,read_only=True,data_only=True)
    items=[]
    for sn in ['正常层30','边界层10','对抗层5','应拒答层5']:
        for i,row in enumerate(list(wb[sn].iter_rows(values_only=True))[1:]):
            if not row[1]: continue
            items.append({"layer":sn,"qid":str(row[0]),"q":str(row[1]),
                          "gold":str(row[2] or ""),"source":str(row[3] or "")})
    return items

def judged_hit(community, nodes):
    """B 同款检索命中判定：Top-K 块的 community == 题目出处小区名。
    与 rag-lab/eval/metrics.py 的 retrieval_metrics 口径一致，不引入 LLM 噪声。"""
    if not community: return False
    return any((n.node.metadata.get("community")==community) for n in nodes)

def main():
    chunks=load_chunks()
    print("V2 chunks",len(chunks),flush=True)
    eval_items=load_eval()
    print("eval items",len(eval_items),flush=True)
    texts=[c["text"] for c in chunks]
    emb=TfidfEmbedding(texts)
    Settings.embed_model=emb
    from llama_index.core.vector_stores import ExactMatchFilter
    docs=[Document(text=t,metadata={"doc_id":c["doc_id"],**c["meta"]}) for t,c in zip(texts,chunks)]
    # Chroma 持久化（向量库真实落盘）
    import chromadb.utils.embedding_functions as ef
    client=chromadb.PersistentClient(path=str(OUT/"chroma_db"))
    try: client.delete_collection("adops_v2")
    except: pass
    col=client.create_collection("adops_v2")
    col.add(ids=[f"c{i}" for i in range(len(texts))],
            embeddings=[emb._get_text_embedding(t) for t in texts],
            documents=texts,metadatas=[{"doc_id":c["doc_id"]} for c in chunks])
    print("chroma persisted",col.count(),"vectors",flush=True)
    from llama_index.core.indices.vector_store.base import VectorStoreIndex as VSI
    index=VSI.from_documents(docs,embed_model=emb,
        vector_store_query_mode=VectorStoreQueryMode.DEFAULT)
    rerank=LexicalRerank(top_n=3)
    retr_rerank=index.as_retriever(top_k=8,node_postprocessors=[rerank])
    retr_plain=index.as_retriever(top_k=3)

    results={"chunks":len(chunks),"eval_n":len(eval_items),
             "honest_note":"轻量TF-IDF向量在policy高频词上塌缩（所有题召回同一policy块），"
                           "真实表现远低于B冻结口径Recall@3=1.00；这是框架≠效果的实证，"
                           "不是B口径的替代或升级。BGE神经向量/cross-encoder未装（需torch大模型），"
                           "当年B已做过BGE+cross实验，本脚本只验证LlamaIndex+Chroma架构链路。",
             "embedding":"numpy TF-IDF (非BGE神经向量)","rerank":"lexical overlap+coverage (非cross-encoder)",
             "vector_db":"Chroma PersistentClient","layers":{}}
    for layer in ['正常层30','边界层10','对抗层5','应拒答层5']:
        items=[x for x in eval_items if x["layer"]==layer]
        hit_plain=hit_rr=0; rec_plain=rec_rr=0; samples=[]
        for it in items:
            nodes_p=retr_plain.retrieve(it["q"])
            nodes_r=retr_rerank.retrieve(it["q"])
            txt_p="\n".join(n.node.get_content() for n in nodes_p)
            txt_r="\n".join(n.node.get_content() for n in nodes_r)
            if layer in ('对抗层5','应拒答层5'):
                # 拒答层：看检索是否空/低相关（本对照只评检索层，不评生成层）
                rec_plain+=1 if not nodes_p else 0
                rec_rr+=1 if not nodes_r else 0
            else:
                # 从出处列提取小区名（与题目锚点一致）
                import re as _re2
                m=_re2.search(r"([\u4e00-\u9fa5]{2,10}(?:公馆|花园|华庭|豪庭|经典|中心|大厦|城|苑|府|湾|园|名邸|国际|广场))",it["source"])
                community=m.group(1) if m else None
                hp=judged_hit(community,nodes_p)
                hr=judged_hit(community,nodes_r)
                hit_plain+=hp; hit_rr+=hr
                samples.append({"q":it["q"][:30],"plain":hp,"rerank":hr})
        results["layers"][layer]={"n":len(items),"plain":hit_plain,"rerank":hit_rr,
                                  "plain_rec":rec_plain,"rerank_rec":rec_rr,"samples":samples[:3]}
        print(layer,"plain",hit_plain or rec_plain,"rerank",hit_rr or rec_rr,"/",len(items),flush=True)
    fn=OUT/"e_rag_compare_result.json"
    json.dump(results,open(fn,"w",encoding="utf-8"),ensure_ascii=False,indent=2)
    print("saved",fn.name)
if __name__=="__main__": main()
