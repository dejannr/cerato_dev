#!/usr/bin/python3
import hashlib, hmac, json, os, pwd, secrets, subprocess, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST='127.0.0.1'; PORT=8040
ROOT='/opt/dev'; STATE='/var/lib/devportal/state.json'
PASSWORD_FILE='/var/lib/devportal/password.hash'; KEY_FILE='/etc/devportal/session.key'
ALLOWED_ORIGIN='https://dev.ceratosystems.com'
with open('/opt/dev/repos.json') as _repos_file: REPOS=json.load(_repos_file)
SESSIONS={}; FAILURES={}; BRIDGES={}; THREADS={}; LOCK=threading.RLock()
try:
 with open(STATE) as _f: THREADS.update(json.load(_f))
except Exception: pass
def save_threads():
 tmp=STATE+'.tmp'
 with open(tmp,'w') as _f: json.dump(THREADS,_f)
 os.chmod(tmp,0o600); os.replace(tmp,STATE)
with open(KEY_FILE,'rb') as f: SESSION_KEY=f.read().strip()

def read_hash():
 with open(PASSWORD_FILE) as f: return f.read().strip()
def check_password(value):
 try:
  kind,n,r,p,salt,digest=read_hash().split('$'); salt=bytes.fromhex(salt); expected=bytes.fromhex(digest)
  if kind!='scrypt': return False
  actual=hashlib.scrypt(value.encode(),salt=salt,n=int(n),r=int(r),p=int(p),dklen=len(expected),maxmem=64*1024*1024)
  return hmac.compare_digest(actual,expected)
 except Exception: return False
def set_password(value):
 salt=secrets.token_bytes(16); digest=hashlib.scrypt(value.encode(),salt=salt,n=32768,r=8,p=1,dklen=64,maxmem=64*1024*1024)
 tmp=PASSWORD_FILE+'.tmp'
 with open(tmp,'w') as f: f.write('scrypt$32768$8$1$'+salt.hex()+'$'+digest.hex()+'\n')
 os.chmod(tmp,0o600); os.replace(tmp,PASSWORD_FILE)
def session_cookie(sid,exp):
 msg=f'{sid}.{exp}'.encode(); sig=hmac.new(SESSION_KEY,msg,hashlib.sha256).hexdigest()
 return f'{sid}.{exp}.{sig}'
def get_session(handler):
 raw=handler.headers.get('Cookie','')
 token=next((p.strip().split('=',1)[1] for p in raw.split(';') if p.strip().startswith('dp_session=')),None)
 if not token: return None
 try:
  sid,exp,sig=token.split('.'); exp=int(exp)
  if exp < int(time.time()): return None
  want=hmac.new(SESSION_KEY,f'{sid}.{exp}'.encode(),hashlib.sha256).hexdigest()
  if not hmac.compare_digest(sig,want): return None
  with LOCK: return SESSIONS.get(sid)
 except Exception: return None

def worker_cmd(repo_id, request):
 cfg=REPOS[repo_id]
 p=subprocess.run(['/usr/bin/sudo','-n','-H','-u',cfg['worker'],'/usr/local/libexec/devportal-git-helper',repo_id],input=json.dumps(request),text=True,capture_output=True,timeout=140,env={'PATH':'/usr/bin:/bin','HOME':'/var/lib/devportal'})
 try: result=json.loads(p.stdout)
 except Exception: raise RuntimeError((p.stderr or 'Repository helper failed').strip()[:1000])
 if p.returncode or not result.get('ok'): raise RuntimeError(result.get('error','Repository operation failed'))
 return result.get('result',{})

class CodexBridge:
 def __init__(self, repo_id):
  self.repo_id=repo_id; cfg=REPOS[repo_id]; self.pending={}; self.events=[]; self.seq=0; self.waiters={}; self.lock=threading.RLock(); self.loaded_thread=False
  cmd=['/usr/bin/sudo','-n','-H','-u',cfg['worker'],cfg['codex']]
  self.proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,bufsize=1,env={'PATH':'/usr/bin:/bin','HOME':'/var/lib/devportal'})
  threading.Thread(target=self._reader,daemon=True).start()
  self.call('initialize',{'clientInfo':{'name':'cerato-dev-portal','title':'Cerato Dev Portal','version':'1.0.0'},'capabilities':{}},20)
  self.notify('initialized',{})
 def _reader(self):
  try:
   for line in self.proc.stdout:
    try: data=json.loads(line)
    except Exception: continue
    if 'id' in data and ('result' in data or 'error' in data):
     with self.lock: q=self.waiters.get(str(data['id']))
     if q: q.put(data)
    elif 'method' in data:
     params=data.get('params') or {}; method=data['method'].lower()
     deny_only=('permission' in method or bool(params.get('additionalPermissions')) or bool(params.get('grantRoot')))
     if 'approval' in method or 'permission' in method:
      if deny_only: data['_portalDenyOnly']=True
      with self.lock: self.pending[str(data.get('id'))]=data
     self.add_event({'method':data['method'],'params':params,'id':data.get('id'),'portalDenyOnly':deny_only})
  except Exception as e: self.add_event({'method':'bridge/error','params':{'message':str(e)}})
 def add_event(self,event):
  with self.lock:
   self.seq+=1; event['seq']=self.seq; self.events.append(event); self.events=self.events[-500:]
 def call(self,method,params=None,timeout=40):
  if self.proc.poll() is not None: raise RuntimeError('Codex app-server stopped. Reopen Dev to reconnect.')
  rid=str(secrets.token_hex(8)); q=__import__('queue').Queue(maxsize=1)
  with self.lock: self.waiters[rid]=q
  packet={'id':rid,'method':method,'params':params or {}}
  try:
   self.proc.stdin.write(json.dumps(packet,separators=(',',':'))+'\n'); self.proc.stdin.flush()
   data=q.get(timeout=timeout)
  except Exception as e: raise RuntimeError(f'Codex app-server request failed: {e}')
  finally:
   with self.lock: self.waiters.pop(rid,None)
  if 'error' in data: raise RuntimeError(data['error'].get('message','Codex request failed'))
  return data.get('result',{})
 def notify(self,method,params=None):
  self.proc.stdin.write(json.dumps({'method':method,'params':params or {}},separators=(',',':'))+'\n'); self.proc.stdin.flush()
 def events_after(self,seq):
  with self.lock: return [e for e in self.events if e['seq']>seq],self.seq
 def resume_thread(self):
  tid=THREADS.get(self.repo_id)
  if tid and not self.loaded_thread:
   cfg=REPOS[self.repo_id]
   self.call('thread/resume',{'threadId':tid,'cwd':cfg['path'],'approvalPolicy':'on-request','excludeTurns':True})
   self.loaded_thread=True
  return tid
 def start_thread(self,model=None):
  if self.repo_id in THREADS: return self.resume_thread()
  cfg=REPOS[self.repo_id]; result=self.call('thread/start',{'cwd':cfg['path'],'model':model,'approvalPolicy':'on-request','sandbox':{'type':'workspaceWrite','writableRoots':[cfg['path']],'networkAccess':False},'baseInstructions':'Work only in the selected repository workspace. Do not access sibling repositories, server secrets, or files outside this workspace. Ask for approval before actions requiring permissions.'})
  thread=result.get('thread',{}); tid=thread.get('id')
  if not tid: raise RuntimeError('Codex did not return a thread ID.')
  THREADS[self.repo_id]=tid; save_threads(); self.loaded_thread=True; return tid

class Handler(BaseHTTPRequestHandler):
 server_version='CeratoDevPortal/1.0'
 def log_message(self,*a): pass
 def send_json(self,status,obj,extra=None):
  data=json.dumps(obj,ensure_ascii=False).encode()
  self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Length',str(len(data)))
  if extra:
   for k,v in extra.items(): self.send_header(k,v)
  self.end_headers(); self.wfile.write(data)
 def body(self):
  n=int(self.headers.get('Content-Length','0'))
  if n>1000000: raise ValueError('Request too large')
  return json.loads(self.rfile.read(n) or b'{}')
 def origin_ok(self): return self.headers.get('Origin')==ALLOWED_ORIGIN
 def csrf_ok(self,s): return s and self.headers.get('X-CSRF-Token')==s['csrf']
 def do_GET(self):
  path=urllib.parse.urlparse(self.path).path
  if path=='/':
   try: data=open(ROOT+'/index.html','rb').read()
   except Exception: data=b'portal is starting'
   self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','same-origin'); self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-src 'self' https:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data); return
  s=get_session(self)
  if path=='/api/auth-check':
   self.send_response(204 if s else 401); self.end_headers(); return
  if path=='/api/whoami': self.send_json(200,{'authenticated':bool(s),'csrf':s['csrf'] if s else None}); return
  if not s: self.send_json(401,{'error':'Sign in required.'}); return
  if path=='/api/repos':
   result=[]
   for rid,cfg in REPOS.items():
    try: status=worker_cmd(rid,{'action':'status'})
    except Exception as e: status={'error':str(e)}
    result.append({'id':rid,'name':cfg['name'],'branch':status.get('branch',''),'status':status.get('status',''),'remote':status.get('remote',''),'viewer':cfg.get('viewer'),'preview':bool(cfg.get('preview'))})
   self.send_json(200,{'repos':result}); return
  if path.startswith('/api/events/'):
   rid=path.rsplit('/',1)[-1]
   if rid not in REPOS: self.send_json(404,{'error':'Unknown repository'}); return
   q=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); after=int(q.get('after',['0'])[0])
   b=BRIDGES.get(rid); events,seq=b.events_after(after) if b else ([],0)
   self.send_json(200,{'events':events,'seq':seq}); return
  self.send_json(404,{'error':'Not found'})
 def do_POST(self):
  path=urllib.parse.urlparse(self.path).path
  if not self.origin_ok(): self.send_json(403,{'error':'Invalid request origin.'}); return
  try: data=self.body()
  except Exception as e: self.send_json(400,{'error':str(e)}); return
  if path=='/api/login':
   ip=self.headers.get('X-Real-IP',self.client_address[0]); now=time.time(); recent=[t for t in FAILURES.get(ip,[]) if now-t<600]
   if len(recent)>=8: self.send_json(429,{'error':'Too many attempts. Wait 10 minutes.'}); return
   if not isinstance(data.get('password'),str) or not check_password(data['password']):
    recent.append(now); FAILURES[ip]=recent; time.sleep(.6); self.send_json(401,{'error':'Incorrect password.'}); return
   FAILURES.pop(ip,None); sid=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(24); exp=int(now+43200)
   with LOCK: SESSIONS[sid]={'csrf':csrf,'expires':exp}
   self.send_json(200,{'ok':True},{'Set-Cookie':f'dp_session={session_cookie(sid,exp)}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=43200'}); return
  s=get_session(self)
  if not s or not self.csrf_ok(s): self.send_json(401,{'error':'Session expired or CSRF check failed.'}); return
  if path=='/api/logout':
   self.send_json(200,{'ok':True},{'Set-Cookie':'dp_session=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0'}); return
  if path=='/api/password':
   old=data.get('current',''); new=data.get('new','')
   if not check_password(old): raise ValueError('Current password is incorrect.')
   if not isinstance(new,str) or len(new)<12 or len(new)>256: raise ValueError('New password must contain 12 to 256 characters.')
   set_password(new)
   with LOCK: SESSIONS.clear()
   self.send_json(200,{'ok':True,'message':'Password changed. Sign in again.'},{'Set-Cookie':'dp_session=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0'}); return
  rid=data.get('repo')
  if rid not in REPOS: self.send_json(400,{'error':'Select a configured repository.'}); return
  try:
   if path=='/api/codex/login':
    b=get_bridge(rid); result=b.call('account/login/start',{'type':'chatgptDeviceCode'}); self.send_json(200,{'login':result}); return
   if path=='/api/codex/status':
    b=get_bridge(rid)
    try: acct=b.call('account/read',{})
    except Exception as e: acct={'error':str(e)}
    try: models=b.call('model/list',{'limit':100})
    except Exception as e: models={'error':str(e)}
    goal=None; goal_error=None; tid=THREADS.get(rid)
    if tid:
     try: goal=b.call('thread/goal/get',{'threadId':tid}).get('goal')
     except Exception as e: goal_error=str(e)
    self.send_json(200,{'account':acct,'models':models,'threadId':tid,'goal':goal,'goalError':goal_error}); return
   if path=='/api/codex/thread':
    b=get_bridge(rid); self.send_json(200,{'threadId':b.start_thread(data.get('model'))}); return
   if path=='/api/codex/history':
    b=get_bridge(rid); tid=b.resume_thread()
    if not tid: self.send_json(200,{'turns':[]}); return
    history=b.call('thread/turns/list',{'threadId':tid,'sortDirection':'asc','limit':50,'itemsView':'full'})
    self.send_json(200,{'turns':history.get('data',[])}); return
   if path=='/api/codex/message':
    msg=data.get('message','').strip()
    if not msg or len(msg)>20000: raise ValueError('Message must be 1 to 20,000 characters.')
    b=get_bridge(rid); tid=b.start_thread(data.get('model'))
    result=b.call('turn/start',{'threadId':tid,'input':[{'type':'text','text':msg}],'model':data.get('model') or None,'approvalPolicy':'on-request'},20)
    self.send_json(200,{'turn':result.get('turn'),'threadId':tid}); return
   if path=='/api/codex/goal':
    objective=data.get('objective','').strip(); b=get_bridge(rid); tid=b.start_thread(data.get('model'))
    try:
     if not objective: result=b.call('thread/goal/get',{'threadId':tid})
     else: result=b.call('thread/goal/set',{'threadId':tid,'objective':objective,'status':'active','origin':'user'})
    except Exception as e:
     if any(x in str(e).lower() for x in ('method not found','unknown method','unsupported method')):
      raise RuntimeError('This installed Codex app-server does not support goal operations.')
     raise
    self.send_json(200,{'goal':result.get('goal')}); return
   if path=='/api/preview':
    action=data.get('action','preview-status')
    if action not in ('preview-start','preview-stop','preview-status'): raise ValueError('Unsupported preview action.')
    result=worker_cmd(rid,{'action':action}); self.send_json(200,result); return
   if path=='/api/git/key':
    result=worker_cmd(rid,{'action':'public-key'}); self.send_json(200,result); return
   if path=='/api/git':
    action=data.get('action')
    if action not in ('status','diff','stage','commit','push'): raise ValueError('Unsupported Git action.')
    if action=='push' and data.get('confirm') is not True: raise ValueError('Confirm push explicitly.')
    result=worker_cmd(rid,{'action':action,'message':data.get('message',''),'paths':data.get('paths',[])}); self.send_json(200,result); return
   if path=='/api/approve':
    b=BRIDGES[rid]; key=str(data.get('id')); request=b.pending.pop(key,None)
    if not request: raise ValueError('Approval request expired or is no longer pending.')
    method=request.get('method','').lower(); deny_only=request.get('_portalDenyOnly',False)
    if 'permission' in method:
     response={'permissions':{}}
    elif deny_only:
     response={'decision':'decline'}
    else:
     response={'decision':'accept' if data.get('approve') is True else 'decline'}
    b.proc.stdin.write(json.dumps({'id':request['id'],'result':response})+'\n'); b.proc.stdin.flush()
    self.send_json(200,{'ok':True}); return
   self.send_json(404,{'error':'Not found'})
  except Exception as e: self.send_json(400,{'error':str(e)[:1200]})

def get_bridge(repo_id):
 with LOCK:
  b=BRIDGES.get(repo_id)
  if b and b.proc.poll() is None: return b
  b=CodexBridge(repo_id); BRIDGES[repo_id]=b; return b

if __name__=='__main__':
 os.chdir(ROOT)
 ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
