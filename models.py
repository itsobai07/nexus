import nyx,errors,person
import os,json,math,time,threading,base64,re,http.client,secrets
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
CLOUD='nvidia/nemotron-3.5-super-vl-120b-a12b'
LOCAL='qwen3.5:4b'
LOCAL_TAGS=(LOCAL,)

def cached_tags():
    root=Path(os.environ.get('OLLAMA_MODELS') or Path.home()/'.ollama/models')
    base=root/'manifests/registry.ollama.ai/library'
    return [tag for tag in LOCAL_TAGS if (base/tag.replace(':','/')).is_file()]

def load_key():
    text = (Path.home() / "Desktop" / "Nvidia-Api-Key.txt").read_text(encoding="utf-8-sig")
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    values = [m[1].strip() for line in lines if (m := re.fullmatch(r"(?:export\s+)?NVIDIA_API_KEY\s*=\s*(.*)", line))]
    if not values and len(lines) == 1:
        values = lines
    if len(values) != 1:
        return None
    key = values[0]
    if key and key[0] in ("'", '"') and key[-1] == key[0]:
        key = key[1:-1]
    if re.fullmatch(r"nvapi-[A-Za-z0-9._~-]{20,}", key) and not any(s in key.lower() for s in ("placeholder", "your_api_key", "your-api-key")):
        return key

def route(v,cloud):
    if cloud:
        return {'flash':nyx.FLASH,'pro':nyx.PRO,'nvidia':CLOUD}[v.get('provider','nvidia')]
    name=v.get('model') or LOCAL
    if name not in LOCAL_TAGS:
        raise ValueError('Choose an approved local model.')
    return name

def proposal(v):
    if not isinstance(v,dict) or set(v)!={'kind','value'} or v.get('kind')!='draft':
        raise ValueError('Unsupported action suggestion.')
    if not isinstance(v['value'],str) or not v['value'].strip() or len(v['value'])>1200:
        raise ValueError('Invalid action text.')
    return v

def validate(v):
    if isinstance(v,dict) and v.get('brain') is True:
        # Written by brain.py on this PC: the prompt, the conversation and results, already without keys.
        if set(v)-{'effort','bare'}!={'brain','text','provider','messages','again'} or v.get('effort','low') not in ('low','high') or v['provider'] not in ('flash','pro') or not isinstance(v['messages'],list):raise ValueError('Invalid content.')
        if len(json.dumps([m for m in v['messages'] if not isinstance(m.get('content'),list)]))>240000:raise ValueError('This conversation is too long. Start a new chat.')
        return v
    if not isinstance(v,dict) or set(v)-{'text','image','provider','history','talkOnly','lastApp','lastAction','long','goal'}:raise ValueError('Invalid content.')
    provider=v.get('provider','nvidia')
    if provider not in ('nvidia','pro','flash') or ('image' in v and provider not in ('nvidia','flash')):
        raise ValueError('Choose Flash or Super VL for snapshots.')
    if 'image' in v and set(v)-{'provider','image','text'}:raise ValueError('Share only a snapshot and question.')
    if {'talkOnly','lastApp','lastAction'}&v.keys() and provider!='flash':raise ValueError('History not allowed.')
    if 'history' in v:v=dict(v,history=nyx.conversation_history(v['history']))
    if 'lastApp' in v:
        import actions
        if v['lastApp'] not in actions.LAUNCH:raise ValueError('Unknown app.')
    if 'lastAction' in v:
        # Only a title from the shared list, never a name, a path or a window title.
        import commands
        if v['lastAction'] not in {c.title for c in commands.COMMANDS.values()}:raise ValueError('Unknown action.')
    if 'long' in v and (v['long'] is not True or v.get('talkOnly') is not True or 'image' in v):raise ValueError('Only a written file may be long.')
    if 'goal' in v and (v['goal'] is not True or v.get('talkOnly') is not True or set(v)-{'text','provider','talkOnly','goal'}):raise ValueError('A goal step carries nothing else.')
    nyx.safe_text(v.get('text'),12000 if v.get('long') or v.get('goal') else 3000)
    if 'image' in v:
        raw=v['image']
        if not isinstance(raw,str) or not raw.startswith('data:image/png;base64,') or len(raw)>600000:raise ValueError('Choose a smaller PNG snapshot.')
        if not base64.b64decode(raw.split(',')[1],validate=True).startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Invalid image.')
    return v

class Gate:
    def __init__(self):
        self.lock=threading.Lock()
        self.busy=0             # questions on their way
        self.until=0
        self.nvidia_until=0
        self.image_until=0
        self.image_failures=0
        self.calls=[]
        self.total=0
    def enter(self,now,nvidia=False,image=False,again=False):
        with self.lock:
            if image and now<self.image_until:
                raise ValueError(f'Super VL image requests paused for {math.ceil(self.image_until-now)} seconds. Read text locally or try later.')
            if nvidia and now<self.nvidia_until:
                raise ValueError(f'NVIDIA asked us to wait. Try again in {math.ceil(self.nvidia_until-now)} seconds.')
            self.calls=[s for s in self.calls if now-s<60]
            # The next thought about the same sentence does not have to wait.
            # Also not the second question beside one that got lost. It was refused here, so a lost one cost up to a minute.
            if (self.busy or now<self.until) and not again or len(self.calls)>=30:raise ValueError('Cloud busy or cooling down. Try later.')
            self.busy+=1
            self.until=now+2
            self.calls.append(now)
            self.total+=1
    def defer(self,seconds,now):
        with self.lock:self.until=max(self.until,now+seconds)
    def defer_nvidia(self,delay):
        with self.lock:self.nvidia_until=max(self.nvidia_until,time.monotonic()+delay)
    def image_wait(self):
        with self.lock:return max(0,math.ceil(self.image_until-time.monotonic()))
    def image_failure(self,delay,screening):
        with self.lock:
            self.image_failures=min(self.image_failures+1,4)
            backoff=(30,60,120,300)[self.image_failures-1]
            delay=max(delay or 0,120 if screening else 0,backoff if delay is None or self.image_failures>1 else 0)
            self.image_until=time.monotonic()+delay
            return delay
    def image_ok(self):
        with self.lock:self.image_failures=self.image_until=0
    def exit(self):
        with self.lock:self.busy=max(0,self.busy-1)

gate=Gate()
def count():return gate.total

def nvidia_failure(job,response):
    code=response.status
    image='image' in job.value and code!=429
    screening=False
    if image and code==503:
        # Keep raw error content out of the transcript and session activity.
        try:
            error=json.loads(response.read(8192)).get('error')
            detail=error.get('message') if isinstance(error,dict) else error
            screening=isinstance(detail,str) and 'content safety screening is temporarily unavailable' in detail.casefold()
        except (ValueError,TypeError,AttributeError,OSError,http.client.HTTPException,RecursionError):pass
    retry=(response.getheader('Retry-After','') or '').strip()
    try:
        seconds=int(retry) if retry.isdigit() else math.ceil((parsedate_to_datetime(retry)-datetime.now(timezone.utc)).total_seconds())
        delay=max(2,min(seconds,86400))
    except (TypeError,ValueError,OverflowError):delay=None
    if image:
        delay=gate.image_failure(delay,screening)
        reason='NVIDIA image screening is unavailable' if screening else 'Super VL could not process the image'
    else:
        delay=delay or (60 if code==429 else 15)
        gate.defer_nvidia(delay)
        reason='Super VL is rate limited' if code==429 else 'Super VL is temporarily unavailable'
    job.retry_after=delay
    raise ValueError(f'NVIDIA HTTP {code} / {reason}. NYX will wait {delay}s. No automatic resend.')

def stream(job):
    v=job.value
    if job.model in (nyx.FLASH,nyx.PRO):
        gate.enter(time.monotonic(),again=v.get('again') is True)
        try:
            return nyx.deepseek(job)
        finally:gate.exit()
    text=v['text']
    headers={'Content-Type':'application/json'}
    nvidia=job.model==CLOUD
    if nvidia:
        try:key=load_key()
        except (OSError,UnicodeError):key=None
        if not key:raise ValueError('NVIDIA key unavailable. Check the external file privately.')
        content=text
        if 'image' in v:content=[dict(type='text',text=text),dict(type='image_url',image_url={'url':v['image']})]
        body=dict(model=CLOUD,messages=[dict(role='system',content=person.words(nyx.SYSTEM)),*nyx.history_messages(v),dict(role='user',content=content)],stream=True,max_tokens=1536,chat_template_kwargs={'enable_thinking':False})
        conn=http.client.HTTPSConnection('integrate.api.nvidia.com',timeout=20 if 'image' in v else 5)
        path='/v1/chat/completions'
        headers.update({'Authorization':'Bearer '+key,'Accept':'text/event-stream'})
    else:
        msgs=[dict(role='system',content=person.words(nyx.SYSTEM))]
        notes=nyx.memory({})
        if notes:msgs.append(dict(role='system',content='Local reference notes: '+json.dumps(notes,ensure_ascii=False)[:1600]))
        past=[] if job.cloud else nyx.conversation_history(v.get('history',[]),limit=8,budget=4800)
        for i,line in enumerate(past):
            msgs.append(dict(role='assistant' if i%2 else 'user',content=line))
        msgs.append(dict(role='user',content=text))
        body=dict(model=job.model,messages=msgs,stream=True,think=False,options={'num_ctx':4096,'num_predict':480})
        conn=http.client.HTTPConnection('127.0.0.1',11434,timeout=25)
        path='/api/chat'
    if job.cloud:
        try:gate.enter(time.monotonic(),nvidia=True,image='image' in v)
        except ValueError:
            if 'image' in v:job.retry_after=gate.image_wait() or None
            raise
    try:
        if job.stop.is_set():return
        if job.cloud:conn.timeout=5
        conn.connect()
        if job.stop.is_set():return
        if nvidia:
            remaining=job.deadline-(time.monotonic()-job.start)
            if remaining<=0:raise TimeoutError()
            conn.sock.settimeout(remaining)
        conn.request('POST',path,json.dumps(body).encode(),headers)
        with conn.getresponse() as r:
            if nvidia and r.status in (429,502,503,504):
                nvidia_failure(job,r)
            if r.status==404 and not job.cloud:
                tags=cached_tags()
                tip=' Choose '+tags[0]+' in Controls.' if tags else ' Check Controls or use direct commands.'
                raise ValueError(job.model+' is unavailable.'+tip)
            if r.status!=200:
                if not nvidia:raise ValueError('Check Ollama, sign-in for cloud and model availability: '+job.model)
                raise ValueError('NVIDIA HTTP '+str(r.status)+'. No automatic retry.')
            if nvidia and 'image' in v:gate.image_ok()
            for _ in range(6000):
                if job.stop.is_set():return
                line=r.readline(131073)
                if not line or len(line)>131072:break
                if nvidia:
                    if not line.startswith(b'data:'):continue
                    line=line[5:].strip()
                    if line==b'[DONE]':return
                try:data=json.loads(line)
                except Exception:raise ValueError('Invalid model response.') from None
                if data.get('error'):raise ValueError('Model reported an error.')
                if nvidia:
                    choices=data.get('choices') or []
                    if not choices:continue
                    msg=choices[0].get('delta') or {}
                else:msg=data.get('message',{})
                if msg.get('tool_calls'):raise ValueError('Unrequested tool call rejected.')
                job.add(msg.get('content') or '')
                if data.get('done') or (nvidia and choices[0].get('finish_reason')=='stop'):return
            raise ValueError('Response interrupted.')
    finally:
        conn.close()
        if job.cloud:gate.exit()

class Job:
    def __init__(self,value,cloud):
        self.id=secrets.token_hex(10)
        self.value=validate(value) if cloud else value
        self.cloud=cloud
        self.snapshot='image' in value
        self.model=route(value,cloud)
        self.cost=0
        self.held=False
        # A plan is thought through before its first word, so it may take longer than an answer.
        self.deadline=75 if value.get('bare') else 25 if self.model==nyx.PRO or value.get('brain') or value.get('long') else 20 if 'image' in value else 10 if self.model==nyx.FLASH else 5
        self.suggestion=None
        self.action=None
        self.text=''
        self.error=''
        self.done=False
        self.heard=False        # the AI has begun to answer
        self.reason=''          # its thoughts before the answer, never shown
        self.cut=False          # the answer reached its longest length
        self.stop=threading.Event()
        self.start=time.monotonic()
        self.first=None
        self.expired=None
        self.retry_after=None
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()
    def add(self,text):
        if self.stop.is_set():return
        if self.first is None and text.strip():
            self.first=time.monotonic()-self.start
            # What was thought through for long is not thrown away when its first word finally comes. The mind has its own patience.
            if self.cloud and self.first>self.deadline and not (self.heard and self.value.get('brain')):raise TimeoutError()
        self.text+=text
        if len(self.text)>30000:raise ValueError('Reply too long.')
    def run(self):
        try:
            stream(self)
            if not self.text.strip() and not self.action:self.error='No visible text returned.'
            if not self.cloud and self.text.strip().startswith('{'):
                try:
                    self.suggestion=proposal(json.loads(self.text))
                    self.text='Review proposed '+self.suggestion['kind']+': '+self.suggestion['value']
                except (ValueError,TypeError):pass
        except TimeoutError:
            if self.model==CLOUD and 'image' in self.value:
                self.retry_after=5
                self.error='Super VL timed out. You can review this snapshot and try again.'
            else:self.error='Response timed out. Direct commands are ready.'
        except ValueError as ex:self.error=str(ex)[:130]
        except Exception as ex:
            errors.record('model',ex)
            self.error=('DeepSeek unavailable. Local commands still work.'+(' This PC can not reach the internet, so check the connection or the VPN.' if isinstance(ex,OSError) else '')) if self.model in (nyx.FLASH,nyx.PRO) else 'NVIDIA unavailable.' if self.model==CLOUD else 'Start Ollama and configure '+self.model+'. Direct commands work offline.'
        if 'image' in self.value:self.value={k:v for k,v in self.value.items() if k!='image'}
        self.ms=round((time.monotonic()-self.start)*1000)
        self.done=True
    def read(self):
        if self.expired:return self.expired
        age=time.monotonic()-self.start
        if not self.done and (age>45 or (self.cloud and self.first is None and age>=self.deadline)):
            self.stop.set()
            self.expired=dict(id=self.id,cloud=self.cloud,retryAfter=5 if self.model==CLOUD and 'image' in self.value else None,suggestion=None,done=True,error='No timely reply. Local controls are ready.',text='',ms=round(age*1000))
            return self.expired
        ready=bool(self.done and self.action and not self.error and not self.stop.is_set())
        return dict(id=self.id,cloud=self.cloud,retryAfter=self.retry_after,model=self.model,cost=self.cost,held=self.held,actionReady=ready,suggestion=self.suggestion,done=self.done,error=self.error,text=self.text,firstMs=round(self.first*1000) if self.first is not None else None,ms=getattr(self,'ms',None))
