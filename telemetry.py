import os,shutil,socket,sys,time,threading,struct,ctypes as c
from pathlib import Path
import actions,tasks

def traffic():
    # MIB_IFROW (32-bit byte counters) for Ethernet and wireless interfaces.
    size=c.c_ulong()
    api=c.windll.iphlpapi.GetIfTable
    api(None,c.byref(size),0)
    if not size.value:return None
    data=c.create_string_buffer(size.value)
    if api(data,c.byref(size),0):return None
    result={}
    for i in range(struct.unpack_from('<I',data)[0]):
        field=lambda n:struct.unpack_from('<I',data,4+860*i+n)[0]
        if field(516) in (6,71) and field(544)==5:result[field(512)]=(field(552),field(576))
    return result

lock=threading.Lock()
prev=None
cache={}
last=0
def snapshot():
    global prev,cache,last
    with lock:
        now=time.monotonic()
        if cache and now-last<1.6:return cache
        disk=shutil.disk_usage(Path.home())
        stats=dict(cpu=None,ram=None,network=None,connected=None,free=round(disk.free/2**30,1),
                   disk=round(100*disk.used/disk.total),volume=None,host=socket.gethostname(),system='Windows' if tasks.win else sys.platform.capitalize(),
                   apps=[],top=[],sample=now,threads=os.cpu_count(),up=None,rammax=None)
        if tasks.win:
            k=c.windll.kernel32
            m=c.create_string_buffer(64)
            struct.pack_into('I',m,0,64)
            if k.GlobalMemoryStatusEx(m):
                _,stats['ram'],total=struct.unpack_from('IIQ',m)
                stats['rammax']=round(total/2**30,1)
            k.GetTickCount64.restype=c.c_uint64
            stats['up']=k.GetTickCount64()//1000
            idle,a,b=[c.c_uint64() for _ in range(3)]
            ok=k.GetSystemTimes(c.byref(idle),c.byref(a),c.byref(b))
            units=a.value+b.value
            try:net=traffic()
            except Exception:net=None
            if net is not None:stats['connected']=bool(net)
            if prev:
                oldt,oldidle,oldnet=prev
                if ok and units>oldt:stats['cpu']=min(100,max(0,round(100-100*(idle.value-oldidle)/(units-oldt))))
                if net and oldnet and net.keys()==oldnet.keys():
                    delta=sum((v-w)%2**32 for key in net for v,w in zip(net[key],oldnet[key]))
                    stats['network']=round(delta/(now-last)/1024,1)
            prev=units,idle.value,net
            try:stats['volume']=actions.windows_volume()
            except OSError:pass
            stats['top']=tasks.memory()[:8]
        stats['apps']=sorted(tasks.apps(),key=lambda x:-(x.get('mb') or 0))
        cache=stats
        last=now
        return cache
