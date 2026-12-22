"""Only a simulation image and one task go to an explicitly enabled loopback vLLM server."""
import base64, http.client, json, os, time
from concurrent.futures import ThreadPoolExecutor

MODEL = os.environ.get('ORBIT_MODEL','Qwen/Qwen3.8-27B-FP8')
POOL = ThreadPoolExecutor(max_workers=1)
LIMIT = 12.0

def choose(jpeg,goal,previous='',port=8000):
    allowed = ['retry','stop'] if previous else ['red','blue','gold','stop']
    prompt = ('仅选可见且直立的目标，红色 red、蓝色 blue、黄色 gold。目标不明确或不可见选 stop。'
              if not previous else
              f'刚才夹爪闭合后未夹住物体，现在已经退回。只在 {previous} 罐清晰可见且直立时选择 retry，否则 stop。')
    payload = dict(model=MODEL,max_tokens=20,temperature=0,stream=False,
        chat_template_kwargs={'enable_thinking':False},
        structured_outputs={'choice':allowed},
        messages=[{'role':'system','content':'你是仿真分拣员。'+prompt+'只输出一个选项 '+','.join(allowed)},
                  {'role':'user','content':[{'type':'text','text':'任务 '+goal},
                      {'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(jpeg).decode()}}]}])
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=LIMIT)
    try:
        conn.request('POST','/v1/chat/completions',json.dumps(payload),{'Content-Type':'application/json'})
        resp=conn.getresponse()
        if resp.status!=200:raise ValueError('vLLM HTTP '+str(resp.status))
        msg=json.loads(resp.read(262144))['choices'][0]
        decision=msg['message']['content'].strip()
        if msg.get('finish_reason')!='stop' or decision not in allowed:raise ValueError('输出不符合约束')
        return decision
    finally:conn.close()
