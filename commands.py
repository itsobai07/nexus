"""Everything NYX and NEXUS can do, listed once. Buttons, voice, Flash, help and approvals all read this."""
from dataclasses import dataclass
import re

@dataclass(frozen=True)
class Command:
    id:str
    title:str
    group:str
    place:str            # where it lives in NEXUS
    level:str            # 'now' acts at once, 'ask' shows a card first
    says:tuple           # example sentences, also the answer to "what can you do?"
    hint:str=''          # what the target is
    undo:bool=False
    step:str=''          # its name inside a task of several steps
    model:bool=False     # Flash may ask for it
    guest:bool=False     # the Kali link may ask for it

def _c(id,title,group,place,level,*says,**extra):
    return Command(id,title,group,place,level,says,**extra)

COMMANDS={c.id:c for c in (
    # Apps and websites
    _c('app.open','Open app','Apps','Apps > Installed apps','now','open spotify','launch whatsapp',hint='Installed app or alias',step='open',model=True,guest=True),
    _c('app.close','Close window','Apps','Apps > Windows','ask','close notepad','close it',model=True,guest=True),
    _c('app.force','Force quit','Apps','Apps > Windows','ask',guest=True),
    _c('app.update','Update a program','Apps','Live World > Weak spots','ask'),
    _c('process.end','End a program','Apps','Task Manager','ask','end task spotify','force quit discord'),
    _c('service.change','Start, stop or restart a service','This PC','Task Manager > Services','ask','restart the print spooler service','stop the anydesk service'),
    _c('nexus.terminal','Terminal','NEXUS','Desktop > Terminal','now'),
    _c('web.open','Open website','Web','Tasks','now','go to example.com','open youtube',hint='Full HTTPS address',step='open_url',model=True),
    _c('web.press','Press a button on a web page','Web','NEXUS Browser','ask'),
    _c('web.search','Google search','Web','Tasks','now','search for black holes','look up the weather',hint='Search terms',step='search',model=True),
    _c('web.play','Play on YouTube','Web','Browser','now','play some lofi on youtube','open youtube and play the interstellar theme',hint='What to play'),
    _c('web.youtube','YouTube search','Web','Tasks','now','search youtube for lofi music','open chrome and search youtube for lofi',hint='Search terms',step='youtube',model=True),
    _c('web.edge_search','Google search in Edge','Web','Tasks','now',hint='Search terms',step='edge_search',model=True),
    _c('web.edge_youtube','YouTube search in Edge','Web','Tasks','now',hint='Search terms',step='edge_youtube',model=True),
    # Windows
    _c('window.focus','Focus window','Windows','Apps > Windows','now','switch to spotify','focus chrome',hint='Unique window title or app',step='focus',model=True,guest=True),
    _c('window.minimize','Minimize','Windows','Apps > Windows','now','minimize chrome','minimize it',hint='Unique window title or app',undo=True,step='minimize',model=True),
    _c('window.maximize','Maximize','Windows','Apps > Windows','now','maximize notepad','maximize it',hint='Unique window title or app',undo=True,step='maximize',model=True),
    _c('window.minimize_all','Minimize all windows','Windows','Apps > Windows','now','minimize all windows','minimize everything',undo=True),
    _c('window.restore','Restore','Windows','Apps > Windows','now','restore notepad','restore spotify',hint='Unique window title or app',step='restore',model=True),
    _c('layout.arrange','Arrange windows','Windows','Apps > Workspaces','now','arrange chrome and notepad side by side','tile my windows'),
    _c('layout.move','Move to a monitor','Windows','Apps > Workspaces','now','move chrome to monitor 2','move notepad to screen 2'),
    _c('layout.save','Save layout','Windows','Apps > Workspaces','now','save workspace study','save my workspace as study'),
    _c('layout.restore','Restore layout','Windows','Apps > Workspaces','now','restore workspace study','restore my workspace study'),
    _c('layout.forget','Forget layout','Windows','Apps > Workspaces','ask','forget workspace study','forget my workspace study'),
    # Pages and controls inside an app
    _c('page.click','Click a control','In the app you use','Chat','ask','click next','click the bottom right button'),
    _c('page.fill','Fill a field','In the app you use','Chat','ask','fill the subject with hello','type hello in the message'),
    _c('page.inspect','List controls','In the app you use','Chat','now','inspect chrome','read the error in chrome'),
    _c('page.watch','Watch a download or installer','In the app you use','Chat','now','watch my downloads','stop monitoring'),
    _c('page.snapshot','Share a snapshot','In the app you use','Chat > Share snapshot','ask'),
    _c('page.read','Read text from a snapshot','In the app you use','Chat > Share snapshot','now'),
    _c('goal.start','Work through a goal in one window','In the app you use','Chat','ask','goal: write an email draft in chrome'),
    _c('goal.resume','Go on with a goal','In the app you use','Chat','now'),
    _c('text.draft','Draft in Notepad','In the app you use','Tasks','ask','type that code into a new notepad window','draft hello there',hint='Text for a new unsaved document',step='draft',model=True),
    # Files
    _c('file.find','Find files','Files','Tasks','now','find report.pdf','find file report',hint='Part of the file name',step='find_file',model=True),
    _c('folder.find','Find a folder','Files','Tasks','now','find the receipts folder','find receipts folder',hint='Folder name or Desktop/Folder name',step='find_folder',model=True),
    _c('file.create','Create empty file','Files','Tasks','now','create file notes.txt','create file todo.md',hint='New file name in Documents/NEXUS',undo=True,step='new_file',model=True),
    _c('folder.create','Create a folder','Files','Tasks','now','make a folder called school','create a new folder named notes in documents',undo=True),
    _c('file.make','Write a file and open it','Files','Tasks','ask','write a python script about prime numbers in vs code','open notepad and write a poem about the sea',undo=True),
    _c('file.keep','Save the last answer as a file','Files','Tasks','now','save that code to a file','open that code in vs code',undo=True),
    _c('file.trash','Move to NYX Trash','Files','Tasks','ask','delete report.pdf','trash report.pdf',undo=True,step='trash_file'),
    _c('file.restore','Restore from NYX Trash','Files','Tasks','ask','undo delete',step='restore_file'),
    _c('folder.organize','Organize a folder','Files','Tasks','ask','organize the receipts folder','sort my downloads',hint='Example: Desktop/Receipts',step='organize_folder',model=True),
    _c('folder.organize_downloads','Organize my real Downloads','Files','Tasks','ask','organize my downloads',step='organize_downloads',model=True),
    _c('folder.organize_sample','Organize sample Downloads','Files','Tasks','ask','organize sample downloads',step='sample_downloads',model=True),
    # This PC
    _c('volume.set','Set volume','Sound','Controls > Output volume','now','volume 50','set volume to 30',hint='0 to 100',undo=True,step='volume',model=True,guest=True),
    _c('volume.change','Louder or quieter','Sound','Controls > Output volume','now','louder','turn down the volume',undo=True),
    _c('volume.mute','Mute or unmute','Sound','Controls > Output volume','now','mute','unmute',undo=True),
    _c('timer.set','Set a timer','Timers','Chat','now','set a timer for 10 minutes','set a tea timer for 3 minutes'),
    _c('timer.show','Show timers','Timers','Chat','now','show timers','how much time is left'),
    _c('timer.cancel','Cancel a timer','Timers','Chat','now','cancel the tea timer','cancel all timers'),
    _c('file.open','Open a document, picture, song or video','Files','Tasks','now','open report.pdf','open my report'),
    _c('folder.open','Open a folder','Files','Tasks','now','open the receipts folder','open receipts folder'),
    _c('pc.battery','Battery','This PC','Overview','now','battery','how much battery do i have'),
    _c('pc.heat','Graphics card temperature','This PC','Chat','now','how hot is my laptop','gpu temperature'),
    _c('pc.fans','Read the fans','This PC','Chat','ask','how fast are my fans','fan rpm'),
    _c('pc.storage','Free space','This PC','Overview','now','how much storage is left','free space'),
    _c('calc.sum','Work out a sum','This PC','Chat','now','what is 5 x 10','use the calculator to do 12 x 3'),
    _c('pc.screenshot','Take a screenshot','This PC','Pictures > Screenshots','now','take a screenshot','screenshot'),
    _c('nyx.help','What NYX can do','Chat','Chat','now','what can you do','help'),
    _c('pc.stats','System vitals','This PC','Overview','now','show system stats','system vitals',step='stats',model=True),
    _c('pc.memory','Memory usage','This PC','Overview','now','check ram','what is using the most ram',step='memory',model=True,guest=True),
    _c('pc.processes','Processes','This PC','Task Manager','now','show processes','what is using the most cpu'),
    _c('pc.services','Services','This PC','Task Manager > Services','now','show services','windows services'),
    _c('pc.reports','Reports','This PC','Apps > Diagnostics','now','system health','show network connections'),
    _c('pc.admin_reports','Administrator reports','This PC','Apps > Diagnostics','ask'),
    _c('pc.media','Play, pause, next song','Sound','Chat','now','pause the music','next song',hint='play, pause, next or previous',step='media',model=True),
    _c('pc.brightness','Screen brightness','This PC','Chat','now','brightness 50','brighter',hint='0 to 100',undo=True,step='brightness',model=True),
    _c('layout.beside','Put the opened apps side by side','Windows','Tasks','now','open notepad and spotify side by side',step='side_by_side',model=True),
    _c('file.newest','Open the newest file','Files','Tasks','now','open my last screenshot','find the newest pdf in my downloads and open it'),
    _c('file.list','List files by kind, size or age','Files','Tasks','now','what videos do i have in my downloads','which files in my downloads are the biggest'),
    _c('pc.page','Open a Windows setting','This PC','Chat','now','turn on bluetooth','dark mode'),
    _c('pc.power','Shut down, restart, sleep or sign out','This PC','Chat','ask','shut down my pc','restart my laptop'),
    _c('pc.stay','Stop a shutdown','This PC','Chat','now','cancel the shutdown'),
    _c('pc.bin','Empty the Recycle Bin','This PC','Chat','ask','empty the recycle bin'),
    _c('alarm.set','Set an alarm','Timers','Chat','now','wake me up at 7','remind me tomorrow at 5 to study'),
    _c('alarm.show','Show alarms','Timers','Chat','now','show my alarms'),
    _c('alarm.cancel','Cancel alarms','Timers','Chat','now','cancel my alarms'),
    _c('app.work','Work inside any app','In the app you use','Chat','ask'),
    _c('file.arrange','Move or rename a file','Files','Chat','ask'),
    _c('page.keys','Scroll, copy, save, zoom','In the app you use','Chat','now','scroll down','save it'),
    _c('page.tab','Close a tab or paste','In the app you use','Chat','ask','close this tab','paste it'),
    _c('app.close_many','Close several windows','Apps','Chat','ask','close all windows','close all chrome windows'),
    _c('pc.terminal','Run a command in the Terminal','This PC','Terminal','ask'),
    _c('pc.workshop','Set up, run or publish a project','This PC','Chat','ask'),
    _c('pc.shell','Run a PowerShell command','This PC','Chat','ask','run powershell get-date'),
    _c('pc.lock','Lock Windows','This PC','Controls > Session','ask','lock my laptop','lock the screen',guest=True),
    _c('wifi.disconnect','Disconnect Wi-Fi','This PC','Controls > Wi-Fi','ask','disconnect wifi','disconnect from wifi',guest=True),
    _c('wifi.reconnect','Reconnect Wi-Fi','This PC','Controls > Wi-Fi','ask','reconnect wifi',guest=True),
    _c('vault.lock','Lock VeraCrypt vault','This PC','Controls > VeraCrypt','ask','lock my vault'),
    # Notes and chat
    _c('note.save','Save local note','Notes','Controls > Personal notes','now','remember that my exam is on sunday','save note buy milk',hint='One note, up to 240 characters',undo=True,step='save_note',model=True),
    _c('note.show','Show notes','Notes','Controls > Personal notes','now','what do you remember','what do you remember about exam'),
    _c('chat.undo','Undo','Chat','Undo button','now','undo','undo that'),
    _c('chat.stop','Stop','Chat','Stop button','now','stop','never mind'),
    _c('chat.model','Choose the AI model','Chat','Chat > model menu','now'),
    _c('chat.talk_only','Talk only','Chat','Chat > Talk only','now'),
    _c('chat.review_voice','Review voice','Chat','Chat > Review voice','now'),
    _c('chat.test_mic','Test microphone','Chat','Chat > Test mic','now'),
    _c('chat.new','New chat','Chat','Chat > New chat','now'),
    # NEXUS pages and settings
    _c('nexus.home','Overview','NEXUS','Overview','now'),
    _c('nexus.apps','Apps','NEXUS','Apps','now','show open windows','show installed apps'),
    _c('nexus.tasks','Tasks','NEXUS','Tasks','now'),
    _c('nexus.control','Controls','NEXUS','Controls','now'),
    _c('nexus.activity','Activity','NEXUS','Activity','now'),
    _c('nexus.hide','Hide panel','NEXUS','Controls > Workspace','now'),
    _c('nexus.station','Station mode','NEXUS','Controls > Station mode','now'),
    _c('nexus.speak','Speak replies','NEXUS','Controls > Speak replies','now'),
    _c('nexus.alerts','Memory alerts','NEXUS','Controls > Mute memory alerts','now'),
    _c('nexus.ram_limit','Memory alert level','NEXUS','Controls > RAM alert %','now'),
    _c('nexus.microphone','Choose microphone','NEXUS','Controls > Microphone','now'),
    _c('nexus.voice_test','Test the voice','NEXUS','Controls > Fish Audio','now'),
    _c('nexus.routine','My routine','NEXUS','Controls > My routine','now'),
    _c('nexus.controller','Connect the console','NEXUS','Controls > ESP32','now'),
    _c('nexus.login','Login','NEXUS','Desktop > Login','ask'),
    _c('nexus.lock','Lock NEXUS','NEXUS','Desktop > Settings > Login','now'),
    _c('nexus.full','NEXUS in full screen','NEXUS','Desktop','now','make nexus full screen'),
    _c('nexus.exit','Exit to Windows','NEXUS','Desktop > top right','now'),
    _c('nexus.look','Wallpaper light, night mode, movement and HUD','NEXUS','Desktop > Settings > Look','now'),
    _c('nexus.reset','Reset preferences','NEXUS','Controls > Preferences','now'),
)}
STEPS={c.step:c for c in COMMANDS.values() if c.step}
# Approval kinds that are not steps. A layout also carries its mode.
KINDS={'work':'pc.workshop','term':'pc.terminal','close':'app.close','update':'app.update','force':'app.force','end':'process.end','web':'web.press','fans':'pc.fans','service':'service.change','indexed':'app.open','inferred':'app.open','site':'web.open','volume':'volume.set','lock':'pc.lock',
       'disconnect':'wifi.disconnect','reconnect':'wifi.reconnect','vault':'vault.lock','interaction':'page.click','draft':'text.draft',
       'cloud':'page.snapshot','diagnostic':'pc.admin_reports','power':'pc.power','bin':'pc.bin','closeall':'app.close_many','keys':'page.tab','make':'file.make','shell':'pc.shell','goal':'goal.start','hands':'app.work','shortcut':'app.work','files':'file.arrange'}
MODES={'tile':'layout.arrange','move':'layout.move','save':'layout.save','restore':'layout.restore','forget':'layout.forget'}

def get(command_id):
    if command_id not in COMMANDS:raise ValueError('Unknown command.')
    return COMMANDS[command_id]

def level(kind,value):
    """The approval level of one prepared request. A task asks when any of its steps asks."""
    if kind=='plan':return 'ask' if any(STEPS[s['action']].level=='ask' for s in value) else 'now'
    if kind=='layout':return get(MODES[value['mode']]).level
    # A guess by the model is always shown first.
    if kind=='inferred':return 'ask'
    return get(KINDS[kind]).level if kind in KINDS else 'ask'

ORDER=('Apps','Web','Windows','In the app you use','Files','Sound','Timers','Notes','This PC')
def overview():
    """The answer to "what can you do?", built from the list so it can never be out of date."""
    lines=['Here is what I can do. Things marked * ask you first.']
    for group in ORDER:
        found=[c for c in COMMANDS.values() if c.group==group and c.says]
        lines.append(group+': '+', '.join('"'+c.says[0]+'"'+('*' if c.level=='ask' else '') for c in found[:6]))
    return '\n'.join([*lines,'Ask "how do I..." for one of them, or just talk to me.'])

FILLER=set('a an the my your this that i you we to do does can could change set turn use find make get take on off in of for is are nyx nexus setting settings option button please it'.split())
def explain(words):
    """Where one command is and what to say. None unless every meaningful word is in its name."""
    wanted=[w for w in re.findall(r'\w+',words.casefold()) if w not in FILLER]
    # A setting answers "where is..." better than a command that merely mentions it.
    for c in sorted(COMMANDS.values(),key=lambda c:c.group!='NEXUS'):
        if wanted and all(re.search(r'\b'+re.escape(w),c.title.casefold()) for w in wanted):
            return c.title+' is in '+c.place+'.'+(' Or say "'+c.says[0]+'".' if c.says else '')

def search(words):
    """Best matches first. Every word must appear in the title, group, place or examples."""
    wanted=set(re.findall(r'\w+',words.casefold()))
    def text(c):return ' '.join([c.title,c.group,c.place,*c.says]).casefold()
    found=[c for c in COMMANDS.values() if wanted and all(re.search(r'\b'+re.escape(w),text(c)) for w in wanted)]
    return sorted(found,key=lambda c:-sum(w in c.title.casefold() for w in wanted))
