# -*- coding: utf-8 -*-
"""给项目 B 应用加输出清洗节点：剥掉 deepseek 的 <think> 推理段再输出。"""
import json, sys
from pathlib import Path
sys.path.insert(0, 'C:/Users/10726/WorkBuddy/SK-20260225MLJY/2026-10-10-10-41-07/.项目C_Dify应用包')
import dify_api as api

AID = '1481e076-8e5e-425f-976c-2a50deed2a61'
CLEAN_ID = '1755000000033'
draft_path = Path('C:/Users/10726/WorkBuddy/SK-20260225MLJY/2026-10-10-10-41-07/.项目B_Dify应用包/_b_draft.json')

def clean_code():
    return '''import re
def main(raw_text: str) -> dict:
    t = raw_text or ""
    # 剥掉 deepseek <think> 推理段（含 <!--dify-deepseek-reasoning--> 标记）
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
    t = re.sub(r"<!--dify-deepseek-reasoning-->", "", t)
    # 去代码围栏
    t = re.sub(r"^```[a-zA-Z]*\\s*|\\s*```$", "", t.strip())
    t = re.sub(r"\\n{3,}", "\\n\\n", t).strip()
    return {"answer": t}
'''

def main():
    import os
    api.login(os.environ.get('DIFY_EMAIL', 'admin@dify.local'),
              os.environ.get('DIFY_PASS', ''))
    j = json.loads(draft_path.read_text(encoding='utf-8'))
    g = j['graph']
    nodes = g['nodes']
    edges = g['edges']

    # 幂等：若已存在清洗节点就跳过
    if any(n['id'] == CLEAN_ID for n in nodes):
        print('clean node already exists')
        return

    llm_id = '1755000000032'
    # 1) 改 edge: llm->end 变 llm->clean, clean->end
    for e in edges:
        if e['source'] == llm_id and e['target'] == 'end':
            e['target'] = CLEAN_ID
            e['id'] = f'{llm_id}-source-{CLEAN_ID}-target'
            e['data']['targetType'] = 'code'
            break
    else:
        print('WARN: llm->end edge not found')

    edges.append({
        'id': f'{CLEAN_ID}-source-end-target', 'source': CLEAN_ID, 'sourceHandle': 'source',
        'target': 'end', 'targetHandle': 'target', 'type': 'custom', 'zIndex': 0,
        'data': {'isInIteration': False, 'isInLoop': False, 'sourceType': 'code', 'targetType': 'end'},
    })

    # 2) 加清洗节点
    nodes.append({
        'id': CLEAN_ID, 'type': 'custom',
        'position': {'x': 1020, 'y': 280}, 'positionAbsolute': {'x': 1020, 'y': 280},
        'width': 244, 'height': 90, 'selected': False,
        'sourcePosition': 'right', 'targetPosition': 'left',
        'data': {
            'type': 'code', 'title': '清洗输出', 'selected': False,
            'code_language': 'python3',
            'code': clean_code(),
            'desc': '剥掉 deepseek 的 <think> 推理段与代码围栏，只留干净回答',
            'variables': [{'variable': 'raw_text', 'value_selector': [llm_id, 'text']}],
            'outputs': {'answer': {'type': 'string', 'children': None}},
        },
    })

    # 3) End 改指向清洗节点
    for n in nodes:
        if n['id'] == 'end':
            for o in n['data']['outputs']:
                if o['variable'] == 'answer':
                    o['value_selector'] = [CLEAN_ID, 'answer']

    # 4) 写回 draft（带 hash 乐观锁）
    payload = {
        'graph': g,
        'features': j.get('features', {}),
        'environment_variables': j.get('environment_variables', []),
        'conversation_variables': j.get('conversation_variables', []),
        'rag_pipeline_variables': j.get('rag_pipeline_variables', []),
    }
    if j.get('hash'):
        payload['hash'] = j['hash']
    st, _, txt = api.call('POST', f'/console/api/apps/{AID}/workflows/draft', payload, timeout=180)
    print('draft-put HTTP', st, txt[:300])
    if st != 200:
        return
    st2, _, t2 = api.call('POST', f'/console/api/apps/{AID}/workflows/publish', timeout=180)
    print('publish HTTP', st2, t2[:300])

if __name__ == '__main__':
    main()
