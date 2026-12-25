import re,subprocess,time,ctypes as c
import tasks,actions

def editable(name,style,text):
    return name.lower() in ('edit','richeditd2dpt','richedit50w') and not style&(32|2048) and text==''

def notepad_window(old):
    """The window this launch opened, or the only Notepad that was already there."""
    rows=[r for r in tasks.apps() if r['name'].casefold()=='notepad' and not r.get('hung')]
    new=[r for r in rows if r['id'] not in old]
    return new[0] if len(new)==1 else rows[0] if len(rows)==1 else None

def blank_editors(hwnd):
    u,H=tasks.u,tasks.H
    found=[]
    @tasks.callback
    def see(ch,_):
        name=c.create_unicode_buffer(80)
        u.GetClassNameW(H(ch),name,80)
        if u.IsWindowVisible(H(ch)) and editable(name.value,u.GetWindowLongW(H(ch),-16),'') and u.GetWindowTextLengthW(H(ch))==0:
            found.append(ch)
        return 1
    u.EnumChildWindows(H(hwnd),see,0)
    return found

def add_tab(row,cancel):
    """Windows 11 reopens old tabs. Ask for a fresh one instead of touching them."""
    import interaction
    buttons=[i for i in interaction.scan(row,cancel)[0] if i['op']=='invoke' and i['name'].casefold() in ('add new tab','new tab')]
    if len(buttons)!=1:return False
    interaction.probe(row,cancel,dict(item=buttons[0],text=''))
    return True

def insert(row,editor,text,cancel):
    u,H=tasks.u,tasks.H
    hwnd,field=row['hw'],H(editor)
    def send(msg,wparam,lparam):
        if cancel() or not u.IsChild(H(hwnd),field) or actions.target(row['id'])['hw']!=hwnd:
            raise ValueError('Target changed. Draft stopped.')
        out=c.c_size_t()
        if not u.SendMessageTimeoutW(field,msg,wparam,lparam,2,900,c.byref(out)):raise ValueError('Editor unavailable.')
        return out.value
    if send(14,0,0):raise ValueError('That Notepad tab is not empty. No text sent.')
    send(12,0,c.c_wchar_p(text))
    check=c.create_unicode_buffer(3000)
    send(13,len(check),check)
    if re.sub(r'\r\n?','\n',check.value)==re.sub(r'\r\n?','\n',text):return 'Draft verified in Notepad. It is unsaved.'
    raise ValueError('Check the new Notepad window. Draft unverified.')

def draft(text,cancel):
    if not text.strip() or len(text)>1200 or any(ord(x)<32 and x not in '\r\n\t' for x in text) or cancel():raise ValueError('Draft cancelled.')
    old={r['id'] for r in tasks.apps()}
    subprocess.Popen([actions.SYS/'notepad.exe'])
    asked=False
    for n in range(40):
        if cancel():raise ValueError('Draft stopped.')
        time.sleep(.15)
        row=notepad_window(old)
        if not row:continue
        blank=blank_editors(row['hw'])
        if len(blank)==1:return insert(row,blank[0],text,cancel)
        # Give a new window a second to finish before asking for a tab, and ask only once.
        if n>=7 and not asked:asked=add_tab(row,cancel)
    raise ValueError('Could not verify a new blank Notepad window. No text sent.')
