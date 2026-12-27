import tempfile,subprocess,shutil,base64,os,io,wave,time,threading,re,json
from pathlib import Path

TOOLS=Path(__file__).resolve().parent/'tools'
TURBO_SHA='317eb69c11673c9de1e1f0d459b253999804ec71ac4c23c17ecf5fbe24e259a1'
TURBO_SIZE=874188075

def cached_model():
    root=Path(os.environ.get('OLLAMA_MODELS') or Path.home()/'.ollama/models')
    blob=root/'blobs'/('sha256-'+TURBO_SHA)
    try:
        if blob.is_file() and blob.stat().st_size==TURBO_SIZE:return blob
    except OSError:pass

def find_model(folder):
    for name in ('ggml-large-v3-turbo-q8_0.bin','ggml-base.en.bin','ggml-base.bin','ggml-small.bin','ggml-tiny.en.bin','ggml-tiny.bin'):
        if (folder/name).is_file():return folder/name

def selected_model():
    override=os.environ.get('NYX_WHISPER_MODEL')
    return Path(override) if override else find_model(TOOLS) or cached_model() or find_model(Path.home())

_found=[None,0,None]        # where it was looked for, when, and what was there
def engine():
    """The desktop asks this every second. Looking through his folders takes long, so the answer holds for a minute."""
    where=(str(TOOLS),os.environ.get('NYX_WHISPER_MODEL'))
    if _found[0]!=where or time.monotonic()-_found[1]>60 or _found[2] and not _found[2][1].is_file():_found[:]=where,time.monotonic(),look()
    return _found[2]
def look():
    exe=TOOLS/'whisper-cli.exe'
    if not exe.is_file():exe=shutil.which('whisper-cli')
    model=selected_model()
    if exe and model and model.is_file():return exe,model
    return None

def recognize(cmd,path,cancel):
    if cancel.is_set():raise ValueError('Stopped.')
    with subprocess.Popen(cmd,env={**os.environ,'NYX_WAV':str(path)},stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as child:
        deadline=time.monotonic()+25
        try:
            while not cancel.is_set():
                try:
                    output=child.communicate(timeout=0.1)[0]
                    if child.returncode:raise subprocess.CalledProcessError(child.returncode,cmd)
                    return output.decode('utf-8-sig',errors='replace').strip()[:3000]
                except subprocess.TimeoutExpired:
                    if time.monotonic()>=deadline:raise
            raise ValueError('Stopped.')
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate()

def clean_transcript(text):
    text=re.sub(r'(?m)^\[\d+:\d+:\d+\.\d+ --> \d+:\d+:\d+\.\d+\]\s*','',text)
    text=' '.join(text.split())
    # Whisper sometimes decodes the last sentence (or pair of sentences)
    # several times. Keep the first copy, including its punctuation.
    kept=[]
    for part in re.split(r'(?<=[.!?]) ',text):
        kept.append(part)
        for n in range(1,min(3,len(kept)//2)+1):
            end=' '.join(kept[-n:])
            if len(end.split())<2 or not end.endswith(('.','!','?')):continue
            if end.casefold()==' '.join(kept[-2*n:-n]).casefold():
                del kept[-n:]
                break
    text=re.sub(r'(?i)^((?:(?:hey|hi|hello|okay|ok|yo)[,.!]? )?)(?:nix|nyx|nicks|knicks|niks)\b',lambda m:m[1]+'NYX',' '.join(kept))
    if re.search(r'(?i)(?:^|\s)(.{1,96}?)(?:\s+\1){5,}(?=\s|$)',text):return ''
    return text

def uncertain_tokens(data):
    scores=[t['p'] for row in data['transcription'] for t in row['tokens']
            if not t['text'].startswith('[_') and any(c.isalnum() for c in t['text'])]
    # Token likelihoods are a review heuristic, not a word accuracy score.
    return not scores or min(scores)<.18 or sum(scores)/len(scores)<.58

def transcribe(audio,language='en',cancel=None,quality=None):
    if language not in ('en','ar','auto'):raise ValueError('Choose English, Arabic or automatic detection.')
    cancel=cancel or threading.Event()
    try:
        raw=base64.b64decode(audio,validate=True)
        with wave.open(io.BytesIO(raw)) as w:
            frames=w.getnframes()
            if w.getparams()[:3]!=(1,2,16000) or not 2500<frames<=480000:raise ValueError()
            pcm=w.readframes(frames)
            if len(pcm)!=frames*2:raise ValueError()
    except Exception:raise ValueError('Hold MIC and speak for up to 30 seconds.') from None
    if not any(abs(x)>120 for x in memoryview(pcm).cast('h')):return ''
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'input.wav'
        path.write_bytes(raw)
        selected=engine()
        if selected:
            exe,model=selected
            if language!='en' and model.name.endswith('.en.bin'):
                raise ValueError('Select English or use a multilingual Whisper model.')
            # 50 encoder positions per second. Leave room for the end of speech.
            # Preserve short wake-word decoding. Give longer English speech
            # more context and compare four alternatives before committing.
            conversation=language=='en' and frames>=32000
            context=min(1500,max(448 if conversation else 256,(frames+319)//320+96))
            # Keep timestamp decoding. Disabling it can loop on short utterances.
            cmd=[exe,'-m',str(model),'-f',str(path),'-l',language,'-np',
                 '-t',str(min(8,os.cpu_count() or 4)),'-ac',str(context),
                 '-bs','4' if conversation else '1','-bo','1','-nf']
            if conversation:cmd+=['--prompt','NYX is a Windows assistant. Apps include Notepad, Chrome, Kali Linux, File Explorer and Task Manager.']
            if quality is not None:
                cmd+=['-ojf','-of',str(path)]
                if quality.get('careful'):
                    cmd[cmd.index('-ac')+1]='0'
                    cmd[cmd.index('-bs')+1]='5'
        else:
            if language!='en':raise ValueError('Arabic and automatic detection require multilingual Whisper.')
            script="""$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$rec=[System.Speech.Recognition.SpeechRecognitionEngine]::new([cultureinfo]'en-US')
$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
$rec.SetInputToWaveFile($env:NYX_WAV)
$r=$rec.Recognize()
if($r -and $r.Confidence -ge 0.55){[Console]::OutputEncoding=[Text.Encoding]::UTF8; $r.Text}
$rec.Dispose()"""
            cmd=[Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe','-NoProfile','-NonInteractive','-Command',script]
        try:
            text=recognize(cmd,path,cancel)
        except (OSError,subprocess.SubprocessError):raise ValueError('Speech unavailable. Check English speech or configure whisper.cpp.') from None
        if selected:
            text=clean_transcript(text)
            if quality is not None and text:
                try:
                    report=json.loads(Path(str(path)+'.json').read_text(encoding='utf-8-sig'))
                    quality['review']=uncertain_tokens(report)
                except (OSError,ValueError,KeyError,TypeError):
                    quality['review']=True
        return '' if text in ('[BLANK_AUDIO]','[Silence]','(silence)') else text
