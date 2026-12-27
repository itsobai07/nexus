"""A complete pretend PC for whole-sentence tests. Nothing here can reach Windows, the network or real files."""
import copy,os,re,tempfile,time
from datetime import datetime
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch
import control as knobs,goal
import actions,automation,catalog,device,diagnostics,interaction,launching,making,models,monitor,nyx,operations,organizer,server,shell,sums,tasks,telemetry,timers,workspaces,taskman,terminal

def control(name,role='Button',op='invoke',area='top left',page=True):
    return dict(name=name,role=role,op=op,key=role+':'+name,area=area,box=[1,1,5,5],page=page)

# What the desktop page says there is in NEXUS (nexusMap in reach.js).
MAP={'NYX':{},'Files':{},'Browser':{},'Terminal':{},'Send':{},'Apps':{'Open now':'','Installed':'','Workspaces':''},'Task Manager':{'Programs':'','Performance':'','Services':''},'Kali':{'Tools':'','Courses':'','Yours':'','All of Kali':''},
     'RSA':{'Keys':'','Message':'','Signature':'','How it works':''},'Settings':{'Look':'How NEXUS looks: Theme wallpaper color, Glass blur','Login':'Who may come in: PIN','Keys':'Everything without the mouse','NYX':'His mind: Spending cost money','Routines':'','Notes':'','Phone':'NYX in your pocket: Phone iphone mobile'},
     'World':{'Earth':'','My PC':'','Weak spots':'','Cameras':''}}
PAGE=[control('Next',area='bottom right'),control('Back',area='bottom left'),control('Send',area='bottom left'),control('Compose'),
      control('Gmail','Hyperlink',area='top right'),control('Images','Hyperlink',area='top right'),control('Settings',area='top right'),
      control('Sign in',area='top right'),control('New Tab',page=False),control('Reload',page=False),control('Close',area='top right',page=False),
      control('Search mail','Edit','fill','top center'),control('To recipients','ComboBox','fill'),control('Subject','Edit','fill'),
      control('Message Body','Edit','fill'),control('Inbox','TabItem','select'),control('Promotions','TabItem','select'),
      control('Delete',area='middle center'),control('Address and search bar','Edit','fill','top center')]
CALCULATOR=[control(n) for n in ('Zero','One','Two','Three','Four','Five','Six','Seven','Eight','Nine','Plus','Minus','Multiply by','Divide by','Equals','Clear','Decimal separator')]
APPS=('Spotify','WhatsApp','Visual Studio Code','Calculator','Discord','Word','Excel','Paint','Steam','Telegram Desktop',
      'Google Chrome','Notepad','VLC media player','Snipping Tool')

class Evening(datetime):
    """It is always half past eight in the evening here, so "at 7" means the same in every test run."""
    @classmethod
    def now(cls,tz=None):return cls(2026,12,22,20,30)

class Shell:
    """A pretend shell. It repeats what is typed and answers a few words."""
    count=0
    def __init__(self,key,name,line,cols,rows,folder):
        terminal.fits(cols,rows);Shell.count+=1
        self.id,self.key,self.name,self.start,self.done,self.code='shell'+str(Shell.count),key,name,0,False,None
        self.folder,self.line,self.typed=str(folder),'',[]
        self.text='PS C:\\Users\\nitro> '
    def write(self,text):
        with terminal._changed:
            self.typed.append(text)
            for ch in text:
                if ch=='\r':self.text+='\r\n'+self.answer(self.line)+('' if self.done else 'PS C:\\Users\\nitro> ');self.line=''
                elif ch=='\x7f':self.line=self.line[:-1];self.text+='\b \b'
                elif ch>=' ':self.line+=ch;self.text+=ch
            terminal._changed.notify_all()
    def answer(self,line):
        if line=='exit':self.done,self.code=True,0
        return {'colors':''.join(f'\x1b[{30+i}m{i} \x1b[{90+i}m{i} ' for i in range(8))+'\x1b[0m\r\n','many':''.join(f'line {i}\r\n' for i in range(200)),'error':"\x1b[91mgit : The term 'git' is not recognized\x1b[0m\r\n"}.get(line,'' if line in ('','exit') else line+' ok\r\n')
    def size(self,cols,rows):terminal.fits(cols,rows);self.shape=(cols,rows)
    def end(self):pass
    def close(self):self.done=True

class World:
    def __init__(self):
        self.temp=tempfile.TemporaryDirectory(prefix='nyx-world-')
        self.root=Path(self.temp.name)
        self.patches=[]
        self.count=0
        real=actions.perform
        def swap(obj,name,value):
            p=patch.object(obj,name,value);p.start();self.patches.append(p)
        def refuse(*a,**k):raise AssertionError('real effect: '+str(a)[:80])
        swap(tasks,'apps',lambda:copy.deepcopy(self.windows))
        swap(tasks,'act',self.act)
        swap(tasks,'memory',lambda:[(100,'fixture')])
        swap(interaction,'probe',self.probe)
        swap(interaction.time,'sleep',lambda s:None)
        swap(actions,'launch',self.launch)
        swap(actions,'browse',lambda browser,url,message,cancelled=None:self.browse(browser,url,message))
        swap(actions,'perform',lambda kind,value:self.did(kind,value) if kind in ('lock','disconnect','reconnect','vault') else real(kind,value))
        swap(actions,'wifi',lambda:dict(name='Wi-Fi',state='connected',profile='sample'))
        swap(actions,'wlan',refuse)
        swap(actions,'windows_volume',self.volume)
        swap(actions,'sounding',lambda seconds=0:{w['pid'] for w in self.windows if w['name'] in self.loud})
        self.loud=set()
        # Programs and shells of the pretend PC. The real ones are never read, ended or started.
        swap(taskman,'table',self.processes);swap(taskman,'cores',lambda:[(i*900,1000) for i in range(8)]);swap(taskman,'facts',lambda pid,birth:('C:/Apps/'+self.names.get(pid,'x')+'.exe',True));swap(taskman,'title',lambda path:'')
        swap(taskman,'connected',lambda:{});swap(taskman,'graphics',lambda:None);swap(taskman,'_at',-9);swap(taskman,'_last',None)
        swap(taskman,'services',lambda fresh=False:copy.deepcopy(self.services));swap(tasks,'end_all',self.end_all);swap(tasks,'elevate',refuse);swap(terminal,'Tab',Shell);swap(terminal,'_open',{})
        self.names={};self.background=[('explorer',900),('lsass',901),('backup',902),('backup',903)]
        self.services=[dict(name=n,display=d,state=st,pid=1,start='Automatic',about='About '+d,other=o,keep=k) for n,d,st,o,k in (('Spooler','Print Spooler','Running',False,False),('WinDefend','Defender Antivirus','Running',False,True),('AnyDesk','AnyDesk Service','Running',True,False))]
        swap(automation,'draft',lambda text,cancel:self.did('draft',text))
        swap(catalog,'inventory',lambda refresh=False:self.inventory)
        swap(catalog,'launch',lambda entry,cancelled=None:self.launch(entry.name))
        swap(monitor,'snapshot',lambda refresh=False:dict(processes=[],services=[],errors=[]))
        swap(diagnostics,'installed',lambda:False)
        swap(diagnostics,'collect',lambda *a:dict(rows=[['Row','Value']],errors=[],limited=False))
        swap(telemetry,'snapshot',lambda:dict(cpu=1,ram=2,disk=3,apps=[],sample=1))
        swap(workspaces,'inventory',lambda:([[0,0,1000,800],[1000,0,2000,800]],[dict(r,screen=1,rect=[0,0,400,400]) for r in copy.deepcopy(self.windows)]))
        swap(device,'mute',self.mute)
        swap(device,'gpu_temperature',lambda:46);swap(device,'fans_known',lambda:False)
        self.light,self.trash=100,(3,5*2**20)
        swap(making,'show',lambda ref,app,cancelled=None:launching.Outcome(ref.path.name+' is open in '+app+'.',True,self.open('Code' if app!='Notepad' else 'notepad',ref.path.name+' - '+app)) if self.did('show',app,ref.path.name) else None)
        swap(making,'editor',lambda app:Path('C:/fake')/app)
        swap(goal,'pointer',lambda:None)
        swap(goal,'ask',lambda text,stopped:dict(action='done',number=0,text='',why='Ready.'))
        swap(shell,'check',lambda command:shell.Checked(command,'read' if command.casefold().startswith('get-') else 'ask','it is not on my list'))
        swap(shell,'run',lambda checked,stopped=None:(self.did('shell',checked.command) and 'output','') )
        swap(knobs,'music',lambda:False);swap(knobs,'media',lambda key:self.did('media',key))
        swap(knobs,'brightness',self.brightness)
        swap(knobs,'press',lambda row,keys:self.did('press',keys,row['title']))
        swap(knobs,'combo',lambda row,names:self.did('keys','+'.join(names),row['title']))
        swap(knobs,'write',lambda row,text:self.did('typed',text,row['title']))
        swap(knobs,'click',lambda row,x,y:self.did('point',x,y,row['title']))
        swap(knobs,'settings_page',lambda name:self.did('settings',name))
        swap(knobs,'power',lambda kind:self.did('power',kind))
        swap(knobs,'stay',lambda:False)
        swap(knobs,'bin_size',lambda:self.trash)
        swap(knobs,'empty_bin',lambda:self.did('empty'))
        swap(timers,'datetime',Evening)
        swap(timers,'store',lambda:self.home/'data'/'alarms.json')
        swap(device,'battery',lambda:dict(percent=82,charging=False,plugged=False,minutes=130))
        swap(device,'screenshot',self.screenshot)
        swap(workspaces,'place',lambda item,stopped:bool(self.did('place',item['title'])))
        swap(models,'Job',self.job)
        swap(nyx,'key',lambda *a:None)
        for target in ('subprocess.Popen','subprocess.run','socket.create_connection','http.client.HTTPSConnection.connect'):
            p=patch(target,refuse);p.start();self.patches.append(p)
        p=patch('os.startfile',self.startfile,create=True);p.start();self.patches.append(p)
        self.inventory={e.key:e for e in (catalog.Entry(n,'Start',n+'!App') for n in APPS)}
        self.place=[patch.object(operations,'HOME',self.root),patch.object(organizer,'SAMPLE',self.root),patch.object(nyx,'DATA',self.root)]
        for p in self.place:p.start()

    def close(self):
        for p in self.place+self.patches:p.stop()
        # The log still writes a line a moment after an answer.
        for n in range(40):
            try:self.temp.cleanup();break
            except OSError:
                if n==39:raise
                time.sleep(.05)

    def reset(self):
        """A fresh PC with six open windows, two files and Gmail in use."""
        self.count+=1
        self.home=home=self.root/str(self.count)
        for name in ('Desktop/Receipts','Documents','Downloads','sample/Downloads','data'):(home/name).mkdir(parents=True)
        (home/'Documents'/'report.pdf').write_text('x')
        (home/'Desktop'/'Receipts'/'invoice1.pdf').write_text('x')
        for made in ('Documents/report.pdf','Desktop/Receipts/invoice1.pdf'):os.utime(home/made,(Evening.now().timestamp()-3600,)*2)
        operations.HOME,organizer.SAMPLE,nyx.DATA=home,home/'sample'/'Downloads',home/'data'
        timers._timers.clear();timers.forget_loaded()
        self.light=100
        self.answer='Here it is.\n```cpp\nint main(){\n    return 0;\n}\n```\n'
        interaction._typed.clear()
        self.fields='### Message body | written\nA text by the AI.'
        self.silent=False
        self.events,self.windows,self.trees,self.level,self.serial=[],[],{},30,100
        self.open('chrome','Inbox - Gmail - Google Chrome',PAGE)
        self.open('notepad','notes.txt - Notepad',[control('Text editor','Document','fill')])
        self.open('Spotify','Spotify Premium',[control('Play'),control('Pause'),control('Next')])
        self.open('explorer','Downloads - File Explorer',[],'CabinetWClass')
        self.open('Code','app.py - Visual Studio Code',[])
        self.open('WhatsApp','WhatsApp',[control('Type a message','Edit','fill')])
        self.session=server.Session()
        self.ask('focus chrome')
        self.events.clear()
        return self

    def processes(self):
        for name,pid,mb in [(w['name'],w['pid'],220) for w in self.windows if isinstance(w['pid'],int)]+[(n,p,40) for n,p in self.background]:
            self.names[pid]=name
            yield dict(pid=pid,parent=0,birth=pid*10,exe=name+'.exe',session=0 if name=='lsass' else 1,time=pid*1000,mb=mb,io=0,threads=4)
    def end_all(self,wanted):
        for pid,birth in wanted:self.did('ended',self.names.get(pid),pid)
        gone={p for p,_ in wanted}
        self.windows=[w for w in self.windows if w['pid'] not in gone];self.background=[b for b in self.background if b[1] not in gone]
        return len(wanted),len(wanted),''
    def did(self,*event):
        self.events.append(event)
        return 'done'
    def open(self,name,title,items=(),cls='Fake'):
        self.serial+=1
        # Settings is a Store app: its window belongs to a frame that may be closed.
        row=tasks.window_row(self.serial,7,self.serial,'ApplicationFrameHost' if name=='SystemSettings' else name,title,'ApplicationFrameWindow' if name=='SystemSettings' else cls,5)
        row['name']=name
        row.update(hung=False,state='normal',active=False,count=1)
        self.windows.append(row)
        self.trees[row['id']]=dict(items=copy.deepcopy(list(items)),lines=[],partial=False)
        return copy.deepcopy(row)
    def act(self,key,op,expected=None):
        row=next((r for r in self.windows if r['id']==key),None)
        if not row:return tasks.result(False,'App closed or changed.')
        self.did('window',op,row['title'])
        if op in ('close','force'):self.windows.remove(row)
        elif op=='focus':
            for other in self.windows:other['active']=other is row
        else:row['state']={'minimize':'minimized','maximize':'maximized','restore':'normal'}[op]
        return tasks.result(True,'Window '+op+' done.')
    def launch(self,name,cancelled=None):
        self.did('launch',name)
        title={'Chrome':'New Tab - Google Chrome','Google Chrome':'New Tab - Google Chrome','Notepad':'Untitled - Notepad','Files':'Home - File Explorer','Downloads':'Downloads - File Explorer'}.get(name,name)
        process={'Edge':'msedge','Files':'explorer','Downloads':'explorer','Calculator':'CalculatorApp','Google Chrome':'chrome','Settings':'SystemSettings','Visual Studio Code':'Code'}.get(name,name.lower())
        items={'Calculator':CALCULATOR,'Notepad':[control('Text editor','Document','fill')],'WhatsApp':[control('Type a message','Edit','fill'),control('Send')]}.get(name,())
        return launching.Outcome(name+' is open.',True,self.open(process,title,items,'CabinetWClass' if process=='explorer' else 'Fake'))
    def screenshot(self):
        self.did('screenshot')
        path=self.home/'Documents'/'NEXUS 2026-12-22 18.30.05.png'
        path.write_bytes(b'x')
        return path
    def startfile(self,path,*rest):
        """Titles are copied from Windows 11, where a folder window ends with "File Explorer"."""
        self.did('open',str(path))
        if Path(path).is_dir():self.open('explorer',Path(path).name+' - File Explorer',[],'CabinetWClass')
    def browse(self,browser,url,message):
        self.did('web',browser,url)
        return launching.Outcome(message or 'Opened '+url.split('/')[2]+' in '+browser+'.',True,self.open('chrome','Page - Google Chrome'))
    def probe(self,window,stop,action=None,capture=False,keys=None):
        if stop():raise ValueError('Stopped.')
        row=next((r for r in self.windows if r['id']==window['id'] and r['title']==window['title']),None)
        if not row:raise ValueError('Windows could not verify that control. Inspect the window again.')
        if keys:
            # The real Calculator answers with its display text.
            if row['name']!='CalculatorApp' or keys[0]!='Clear' or keys[-1]!='Equals':raise ValueError('Windows could not verify that control.')
            self.did('keys',' '.join(keys[1:-1]))
            names={v:k for k,v in {**sums.SIGNS,**sums.DIGITS}.items()}
            return dict(items=[],lines=['Calculator','Display is '+sums.answer(''.join(names[k] for k in keys[1:-1]))])
        if action:
            self.did('control',row['title'],action['item']['name'],action['text'])
            return dict(result='verified')
        return copy.deepcopy(self.trees[row['id']])
    def volume(self,level=None):
        if level is not None:
            self.did('volume',level)
            self.level=level
        return self.level
    def brightness(self,level=None):
        if level is not None:
            self.light=max(0,min(100,level))
            self.did('brightness',self.light)
        return self.light
    def mute(self,on=None):
        if on is not None:
            self.did('mute',on)
            self.silent=on
        return self.silent
    def job(self,value,cloud):
        if value['text'].startswith('The user fills in'):
            self.did('writes')
            self.asked=value['text']
            return SimpleNamespace(thread=SimpleNamespace(is_alive=lambda:False,join=lambda t:None),stop=Event(),error='',cut=False,text=self.fields)
        if value.get('long'):
            self.did('writes')
            return SimpleNamespace(thread=SimpleNamespace(is_alive=lambda:False,join=lambda t:None),stop=Event(),error='',cut=False,text=self.answer)
        self.did('chat','talk' if value.get('talkOnly') else 'tools')
        return SimpleNamespace(id='job',value=value,cloud=cloud,stop=Event(),action=None,model=nyx.FLASH,start=time.monotonic(),
                               read=lambda:dict(id='job',done=False,text='',actionReady=False))

    def ask(self,text,tab='a',**extra):
        return self.session.dispatch('command',dict(dict(kind='text',value=text,tab=tab,route='flash'),**extra))
    def confirm(self,pending,tab='a'):
        return self.session.dispatch('confirm',dict(id=pending['id'],tab=tab))
    def finish(self):
        end=time.monotonic()+3
        while self.session.running() and time.monotonic()<end:Event().wait(.001)

    def outcome(self,text,keep=False):
        """Two stable columns: what kind of result, and which target. A conversation keeps the same PC."""
        if not keep:self.reset()
        self.events.clear()
        try:reply=self.ask(text)
        except ValueError as error:return 'say',self.tidy(str(error))
        self.finish()
        if reply.get('pending'):
            p=reply['pending']
            preview=p.get('preview')
            preview=preview if isinstance(preview,str) else (preview or {}).get('text','')
            return 'card:'+p['kind'],self.tidy(p['title']+(' | '+preview if preview else ''))
        if reply.get('plan'):return 'do:task',self.tidy(self.session.plan.read()['outcome'])
        if reply.get('job'):return 'chat',self.events[-1][1]
        if self.events:return 'do:'+self.events[0][0],self.tidy(' + '.join('/'.join(map(str,e[1:])) for e in self.events))
        return 'say',self.tidy((reply.get('message') or '')+(' ['+reply['section']+']' if reply.get('section') else '')+''.join(' ['+w['title'][:30]+']' for w in reply.get('windowChoices',())))
    def tidy(self,text):
        text=text.replace(str(self.home),'~').replace('\\','/')
        text=re.sub(r"It.s \d{1,2}:\d\d [AP]M",'It is <time>',text)
        text=re.sub(r'\d{1,2}:\d\d [AP]M today','<time> today',text)
        text=re.sub(r'\w+day, \d+ \w+ \d{4}','<date>',text)
        return ' '.join(text.split())[:150]
