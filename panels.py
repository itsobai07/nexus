"""Desktop handoff between a single NEXUS session and regular user windows."""
import time
import tasks

marker=''
station=False

def panel(rows):
    if not marker:return None
    matches=[r for r in rows if r.get('title','').startswith(marker)
             and r['name'].casefold() in ('msedge','chrome','firefox','brave','opera')]
    return matches[0] if len(matches)==1 else None

def fill():
    """NEXUS over the whole screen, like F11 pressed by hand."""
    import control
    from ctypes import byref
    from ctypes import wintypes as w
    row=panel(tasks.apps())
    if not row:raise ValueError('The window of NEXUS is not open.')
    u,h=tasks.u,tasks.H(row['hw'])
    def full():r=w.RECT();u.GetWindowRect(h,byref(r));return r.left<=0 and r.top<=0 and r.right>=u.GetSystemMetrics(0) and r.bottom>=u.GetSystemMetrics(1) and not u.GetWindowLongW(h,-16)&0xC00000
    tasks.focus(row['hw'])
    if full():return 'NEXUS fills the screen already.'
    time.sleep(.2)
    if u.GetForegroundWindow()!=row['hw']:raise ValueError('Windows did not bring NEXUS to the front.')
    control._send(control._key(0x7A),control._key(0x7A,0,2))
    for _ in range(30):
        time.sleep(.1)
        if full():return 'NEXUS fills the screen now.'
    raise ValueError('NEXUS did not go to full screen.')
def hide(current,leaving=False):
    import stage
    # On the desktop, apps float above NEXUS instead of NEXUS going away.
    if stage.on() and not leaving:return stage.show()
    # Only minimize our own foreground panel. A different foreground app
    # means the user switched away while this command was running.
    if not tasks.win:return False
    fresh=panel(tasks.apps())
    if not fresh or fresh['id']!=current['id'] or not fresh.get('active'):return False
    h=tasks.H(fresh['hw'])
    if tasks.u.GetForegroundWindow()!=fresh['hw']:return False
    tasks.u.ShowWindowAsync(h,6)
    for _ in range(12):
        if tasks.u.IsIconic(h):return True
        time.sleep(.025)
    return False

def switch(rows,current,target=None,exclude=None):
    if target is None:
        # Windows enumerates in stacking order. Do not revive minimized
        # apps or jump into another NEXUS session.
        target=next((r for r in rows if r['id'] not in (current['id'],exclude)
            and not r.get('hung') and r.get('state')!='minimized'
            and not r.get('title','').startswith('NEXUS // ')),None)
    if not target:
        hidden=hide(current)
        return tasks.result(hidden,'NEXUS minimized.' if hidden else 'No other visible app. Use Alt+Tab.')
    result=tasks.act(target['id'],'focus',target['hw'])
    if result['ok']:return result
    # Nothing may be laid over an administrator window or moved in it, so NEXUS makes room instead.
    if target.get('admin') and current.get('active') and hide(current,True):
        tasks.focus(target['hw'])
        return tasks.result(True,target['name']+' is in front now. It runs as administrator, so you use it with your mouse. Ctrl + Alt + N brings me back.')
    if current.get('active') and result['message'].startswith('Windows kept') and hide(current):
        if any(r['id']==target['id'] and r.get('active') for r in tasks.apps()):
            return tasks.result(True,'Switched window.')
    return result

def toggle():
    import door
    if door.visited:return door.leave_nexus()
    rows=tasks.apps()
    current=panel(rows)
    if not current:return tasks.result(False,'NEXUS window unavailable. Use Alt+Tab.')
    import stage
    if not current.get('active'):return tasks.act(current['id'],'focus',current['hw'])
    if stage.on():return tasks.result(hide(current,True),'Windows is in front.')
    return switch(rows,current)

def attention():
    """Flash the NEXUS taskbar button. Never take over the window the user is working in."""
    current=panel(tasks.apps()) if marker else None
    if current and not current.get('active'):tasks.u.FlashWindow(tasks.H(current['hw']),1)

def foreground_panel():
    if station or not marker:return None
    current=panel(tasks.apps())
    return current if current and current.get('active') else None

def reveal(before,items,stopped):
    import stage
    if stage.on():
        rows={r['id']:r for r in tasks.apps()}
        for item in items:
            if item['id'] in rows and not stopped():stage.take(rows[item['id']])
        return ''
    if not before or stopped() or station:return ''
    rows=tasks.apps()
    current=panel(rows)
    if not current or current['id']!=before['id'] or not current.get('active'):return ''
    visible={r['id']:r for r in rows if r.get('state')!='minimized' and r.get('canArrange') and not r.get('hung')}
    targets=[visible[item['id']] for item in items if item['id'] in visible and visible[item['id']]['title']==item['title']]
    if not targets:return ''
    # Keep the verified group together directly under the dashboard.
    for target in reversed(targets):
        if stopped() or tasks.u.GetForegroundWindow()!=current['hw']:return ''
        tasks.u.SetWindowPos(tasks.H(target['hw']),tasks.H(current['hw']),0,0,0,0,0x4013)
    if stopped():return ''
    return '' if hide(current) else ' Use Alt+Tab to see the layout.'

def manage(row,op):
    if not marker or station or op not in ('focus','restore','maximize','minimize'):
        return tasks.act(row['id'],op,row['hw'])
    before=panel(tasks.apps())
    if not before or not before.get('active') or row['id']==before['id']:
        return tasks.act(row['id'],op,row['hw'])
    if op=='focus':return switch([],before,row)
    result=tasks.act(row['id'],op,row['hw'])
    if not result['ok']:return result
    rows=tasks.apps()
    current=panel(rows)
    if not current or current['id']!=before['id'] or not current.get('active'):return result
    target=next((r for r in rows if r['id']==row['id']),None)
    if not target:return result
    changed=switch(rows,current,None if op=='minimize' else target,row['id'])
    if not changed['ok']:result['message']+=' '+changed['message']
    return result
