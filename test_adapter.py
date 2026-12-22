"""Loopback contract test, scripted answers only. No model or credentials needed."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import json,base64,planner,os,instance_lab
from unittest.mock import patch
from trial import Recovery,run
from tempfile import TemporaryDirectory

numbered = os.getenv('ORBIT_INSTANCE') == '1'
answers=['invalid','2' if numbered else 'red','retry']
seen=[]
class Mock(BaseHTTPRequestHandler):
 def do_POST(self):
  assert self.path=='/v1/chat/completions'
  data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
  options=data['structured_outputs']['choice']
  assert not data['chat_template_kwargs']['enable_thinking']
  url=data['messages'][1]['content'][1]['image_url']['url']
  jpg=base64.b64decode(url.split(',')[1],validate=True)
  assert jpg.startswith(b'\xff\xd8')
  seen.append(jpg)
  result=answers.pop(0)
  if result!='invalid':assert result in options
  self.send_response(200)
  self.end_headers()
  self.wfile.write(json.dumps(dict(choices=[dict(message=dict(content=result),finish_reason='stop')])).encode())

if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),Mock) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  port=server.server_port
  real=planner.choose
  select=instance_lab.select
  with patch.object(instance_lab,'select',lambda image,n,goal,_:select(image,n,goal,port)):
   try:
    try:real((Path(__file__).parent/'samples/0.jpg').read_bytes(),'拿红罐',port=port)
    except ValueError as e:assert '输出不符合约束' in str(e)
    else:raise AssertionError('invalid response accepted')
    with patch.object(planner,'choose',lambda *args:real(*args,port=port)),TemporaryDirectory() as tmp:
     s=Recovery(True)
     try:
      r=run(s,Path(tmp)/'mock','red','once',True)
      assert r['phase']=='放置成功' and r['attempts']==2 and not answers and seen[1]!=seen[2],r
     finally:s.b.close()
   finally:server.shutdown()
  print('PASS mock HTTP only: invalid action rejected, two distinct images, retry and placement')
