"""Turn Windows launch observations into an honest result for chat and queued actions."""
import time
from pathlib import Path
import tasks

class Outcome(str):
    def __new__(cls,message,verified,window=None):
        result=super().__new__(cls,message)
        result.verified=verified
        result.window=window
        return result

def norm(value):
    return ' '.join(value.casefold().split())

def relevant(row,label,exe='',pid=None,folder=None):
    if row.get('title','').startswith('NEXUS // '):return False
    name=norm(row['name'])
    title=norm(row.get('title',''))
    if label=='Tor' and not row.get('torBrowser'):return False
    if folder:
        import operations
        return name=='explorer' and row.get('canClose') and operations.folder_title(title)==norm(Path(folder).name)
    if exe:
        return name==norm(exe)
    if pid and row.get('pid')==pid:return True
    target=norm(label)
    return name==target or title==target or any(title.endswith(sep+target) for sep in (' - ',' – ',' — '))

def ordinary(row):
    """Not a Windows question such as "Do you want to allow this?"."""
    return norm(row['name']) not in ('consent','pickerhost','openwith','smartscreen','credentialuibroker','applicationframehost','shellexperiencehost') and row.get('cls') not in ('#32770','Shell_SystemDialog','Shell_SystemDialogProxy') and not row.get('title','').startswith('NEXUS // ')

def observe(label,before,*,exe='',pid=None,folder=None,cancelled=lambda:False,attempts=17):
    previous={row['id']:row for row in before if 'id' in row}
    stranger=None
    for turn in range(attempts):
        if cancelled():raise ValueError('Stopped.')
        rows=tasks.apps()
        matches=[row for row in rows if relevant(row,label,exe,pid,folder)]
        arrived=[r for r in matches if not r.get('hung') and (r.get('id') not in previous or
                 r.get('active') and not previous[r['id']].get('active'))]
        if arrived:
            if label=='Kali':
                return Outcome('VMware is open. I could not verify that Kali finished starting.',False)
            # Do not silently bind the first of several windows created together.
            chosen=arrived if len(arrived)==1 else [r for r in arrived if r.get('active')]
            window=chosen[0] if len(chosen)==1 else None
            prior=window and window.get('id') in previous
            return Outcome(label+' is open.' if not prior else label+' is now in front.',True,window)
        # An app that is already open and stays as it was needs no longer wait.
        if matches and turn>=16:break
        # Some apps open under another name: Git Bash is "mintty", Terminal is "WindowsTerminal".
        # The one new window in front, seen twice in a row, is the app that was just started.
        new=[r for r in rows if 'id' in r and r['id'] not in previous]
        last,stranger=stranger,new[0]['id'] if len(new)==1 and new[0].get('active') and not new[0].get('hung') and ordinary(new[0]) else None
        if turn>=4 and not matches and label!='Kali' and stranger and stranger==last:return Outcome(label+' is open.',True,new[0])
        time.sleep(.15)
    if matches:
        if all(r.get('hung') for r in matches):
            return Outcome(label+' is not responding. Check the Windows view.',False)
        return Outcome(label+' is already open.',False,matches[0] if len(matches)==1 else None)
    return Outcome(f"I asked Windows to open {label}. I couldn't confirm a visible window.",False)
