// Framework 4.8. Both paths use the same fixed read-only report table.
// No incoming pipe data, paths, query strings or commands from the dashboard.
using System;
using System.IO;
using System.IO.Pipes;
using System.Collections.Generic;
using System.Security.Principal;
using System.Security.AccessControl;
using System.Diagnostics;
using System.Diagnostics.Eventing.Reader;
using System.Management;
using System.ServiceProcess;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

sealed class Report {
    public List<string[]> rows = new List<string[]>();
    public List<string> errors = new List<string>();
    public bool limited;
    const int MaxRows=1024;
    public static bool Known(string key) {
        switch(key) {
            case "services": case "tasks": case "events": case "defender":
            case "startup": case "network": case "hardware": case "origins": return true;
            default:return false;
        }
    }
    static string Text(object x) {
        if(x==null || string.IsNullOrWhiteSpace(x.ToString()))return "Unavailable";
        string s=x.ToString().Replace('\r',' ').Replace('\n',' ').Replace('\t',' ');
        return s.Length>360 ? s.Substring(0,357)+"..." : s;
    }
    void Add(object name,object value) {
        if(rows.Count>=MaxRows){limited=true;return;}
        rows.Add(new string[]{Text(name),Text(value)});
    }
    static string Stamp(object raw) {
        if(raw==null)return "Unavailable";
        try{return ManagementDateTimeConverter.ToDateTime(raw.ToString()).ToString("yyyy-MM-dd HH:mm");}
        catch(ArgumentException){return "Unavailable";}
    }
    void Query(string label,string scope,string query,Action<ManagementObject> show) {
        try {
            var options=new EnumerationOptions { ReturnImmediately=true, Rewindable=false, Timeout=TimeSpan.FromSeconds(6) };
            using(var reader=new ManagementObjectSearcher(@"root\"+scope,query,options))
            using(var items=reader.Get()) {
                foreach(ManagementObject x in items)using(x) {
                    if(rows.Count>=MaxRows){limited=true;break;}
                    show(x);
                }
            }
        } catch(Exception) {errors.Add(label+" unavailable. Check access and the Windows data provider.");}
    }
    void Events() {
        try {
            const string filter="*[System[(Level=1 or Level=2) and TimeCreated[timediff(@SystemTime) <= 86400000]]]";
            var q=new EventLogQuery("System",PathType.LogName,filter){ReverseDirection=true};
            using(var reader=new EventLogReader(q)) {
                for(int i=0;i<=60;i++)using(EventRecord item=reader.ReadEvent()) {
                    if(item==null)break;
                    if(i==60){limited=true;break;}
                    Add(String.Format("{0:yyyy-MM-dd HH:mm} / {1}",item.TimeCreated,item.Level==1?"Critical":"Error"),
                        item.ProviderName+" / ID "+item.Id);
                }
            }
        } catch(Exception){errors.Add("System event log unavailable.");}
    }
    void Fallback(string key) {
        try {
            if(key=="origins"){
                foreach(var p in Process.GetProcesses())using(p){
                    if(rows.Count>=MaxRows){limited=true;break;}
                    try {
                        string label=p.ProcessName+" / PID "+p.Id;
                        string path=null;
                        try{path=p.MainModule.FileName;}catch(Exception){}
                        Add(label,path);
                    }catch(Exception){}
                }
            }else if(key=="network"){
                var ip=System.Net.NetworkInformation.IPGlobalProperties.GetIPGlobalProperties();
                foreach(var entry in ip.GetActiveTcpConnections())
                    if(entry.State==System.Net.NetworkInformation.TcpState.Established)Add(entry.LocalEndPoint,"Connected to "+entry.RemoteEndPoint);
                foreach(var item in ip.GetActiveTcpListeners())Add(item,"Listening");
            }else if(key=="hardware"){
                Add("Logical processors",Environment.ProcessorCount);
                Add("64-bit operating system",Environment.Is64BitOperatingSystem);
                using(var cpu=Microsoft.Win32.Registry.LocalMachine.OpenSubKey(@"HARDWARE\DESCRIPTION\System\CentralProcessor\0"))
                    if(cpu!=null)Add("Processor",cpu.GetValue("ProcessorNameString"));
            }else if(key=="startup"){
                foreach(var hive in new[]{Microsoft.Win32.Registry.LocalMachine,Microsoft.Win32.Registry.CurrentUser}){
                    if(hive==Microsoft.Win32.Registry.CurrentUser && WindowsIdentity.GetCurrent().IsSystem)continue;
                    foreach(var name in new[]{"Run","RunOnce"})
                        using(var sub=hive.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\"+name))
                            if(sub!=null)foreach(string value in sub.GetValueNames())Add(value,sub.Name);
                }
            }else if(key=="services"){
                foreach(var service in ServiceController.GetServices())using(service)Add(service.DisplayName,service.Status);
            }
        } catch(Exception){}
        if(rows.Count>0)errors.Add("Showing fallback data with limited fields.");
    }
    void Collect(string key) {
        const string cim="cimv2",def=@"Microsoft\Windows\Defender",std="StandardCimv2";
        switch(key){
        case "events":Events();break;
        case "services":
            Query("Services",cim,"SELECT Name,DisplayName,State,StartMode,ProcessId FROM Win32_Service",
                x=>Add(x["DisplayName"],x["Name"]+" / "+x["State"]+" / "+x["StartMode"]+" / PID "+x["ProcessId"]));break;
        case "tasks":
            Query("Scheduled tasks",@"Microsoft\Windows\TaskScheduler","SELECT TaskPath,TaskName,State FROM MSFT_ScheduledTask",
                x=>{int i=Convert.ToInt32(x["State"]);string[] states={"Unknown","Disabled","Queued","Ready","Running"};
                    Add(Text(x["TaskPath"])+x["TaskName"],i>=0 && i<states.Length?states[i]:"Unknown");});break;
        case "network":
            Query("TCP connections",std,"SELECT LocalAddress,LocalPort,RemoteAddress,RemotePort,OwningProcess,State FROM MSFT_NetTCPConnection WHERE State=5 OR State=2",
                x=>Add("PID "+x["OwningProcess"]+" / "+x["LocalAddress"]+":"+x["LocalPort"],
                Convert.ToInt32(x["State"])==2?"Listening":"Connected to "+x["RemoteAddress"]+":"+x["RemotePort"]));break;
        case "startup":
            Query("Startup applications",cim,"SELECT Name,Location FROM Win32_StartupCommand",x=>Add(x["Name"],x["Location"]));break;
        case "origins":
            Query("Process origins",cim,"SELECT ProcessId,Name,ExecutablePath FROM Win32_Process",
                x=>Add(x["Name"]+" / PID "+x["ProcessId"],x["ExecutablePath"]));break;
        case "hardware":
            Query("Computer",cim,"SELECT Manufacturer,Model,TotalPhysicalMemory FROM Win32_ComputerSystem",
                x=>{Add("System",x["Manufacturer"]+" "+x["Model"]);Add("RAM",Math.Round(Convert.ToDouble(x["TotalPhysicalMemory"])/1073741824,1)+" GiB");});
            Query("CPU",cim,"SELECT Name,NumberOfCores,NumberOfLogicalProcessors FROM Win32_Processor",
                x=>Add("CPU",x["Name"]+" / "+x["NumberOfCores"]+" cores / "+x["NumberOfLogicalProcessors"]+" threads"));
            Query("Graphics",cim,"SELECT Name,DriverVersion FROM Win32_VideoController",x=>Add("GPU",x["Name"]+" / driver "+x["DriverVersion"]));
            Query("Storage",cim,"SELECT Model,Status FROM Win32_DiskDrive",x=>Add(x["Model"],x["Status"]));break;
        case "defender":
            Query("Defender status",def,"SELECT AntivirusEnabled,RealTimeProtectionEnabled,AntivirusSignatureLastUpdated,QuickScanEndTime,FullScanEndTime FROM MSFT_MpComputerStatus",
                x=>{Add("Antivirus enabled",x["AntivirusEnabled"]);Add("Real-time protection",x["RealTimeProtectionEnabled"]);
                    Add("Signatures updated",Stamp(x["AntivirusSignatureLastUpdated"]));Add("Last quick scan ended",Stamp(x["QuickScanEndTime"]));
                    Add("Last full scan ended",Stamp(x["FullScanEndTime"]));});
            Query("Defender detection history",def,"SELECT ThreatID,InitialDetectionTime,ActionSuccess FROM MSFT_MpThreatDetection",
                x=>Add("Threat "+x["ThreatID"],Stamp(x["InitialDetectionTime"])+" / Action succeeded: "+Text(x["ActionSuccess"])));break;
        default:throw new ArgumentException();
        }
    }
    public static string Read(string key){
        var report=new Report();
        report.Collect(key);
        if(report.errors.Count>0 && report.rows.Count==0)report.Fallback(key);
        return new JavaScriptSerializer().Serialize(report);
    }
}

sealed class Diagnostics : ServiceBase {
    const string NameOfService="Nexus05Diagnostics";
    const string Prefix="Nexus05.Report.";
    readonly SecurityIdentifier owner;
    Diagnostics(SecurityIdentifier sid){owner=sid;ServiceName=NameOfService;AutoLog=false;}
    // The operator can only read the output. Exclude network logons.
    internal static PipeSecurity Policy(SecurityIdentifier sid){
        var acl=new PipeSecurity();
        acl.SetAccessRuleProtection(true,false);
        acl.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(WellKnownSidType.NetworkSid,null),PipeAccessRights.FullControl,AccessControlType.Deny));
        acl.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(WellKnownSidType.LocalSystemSid,null),PipeAccessRights.FullControl,AccessControlType.Allow));
        acl.AddAccessRule(new PipeAccessRule(sid,PipeAccessRights.Read|PipeAccessRights.Synchronize,AccessControlType.Allow));
        return acl;
    }
    internal static void Serve(string key,string nonce,SecurityIdentifier sid){
        using(var pipe=new NamedPipeServerStream(Prefix+nonce,PipeDirection.Out,1,PipeTransmissionMode.Byte,PipeOptions.Asynchronous,4096,65536,Policy(sid))){
            var pending=pipe.BeginWaitForConnection(null,null);
            if(!pending.AsyncWaitHandle.WaitOne(9000))return;
            pipe.EndWaitForConnection(pending);
#if TEST_PIPE
            byte[] data=Encoding.UTF8.GetBytes("fixture:"+new string('x',100000));
#else
            byte[] data=Encoding.UTF8.GetBytes(Report.Read(key));
#endif
            var write=pipe.BeginWrite(data,0,data.Length,null,null);
            if(write.AsyncWaitHandle.WaitOne(6000)){pipe.EndWrite(write);pipe.WaitForPipeDrain();}
        }
    }
    protected override void OnStart(string[] args){
        Guid id;
        if(args.Length!=2 || !Report.Known(args[0]) || !Guid.TryParseExact(args[1],"N",out id))throw new ArgumentException();
        var job=new Thread(delegate(){
            try{Serve(args[0],id.ToString("N"),owner);}
            catch(Exception){}
            finally{Stop();}
        });
        job.IsBackground=true;
        job.Start();
        // This is a standalone, single-report service process.
        var watchdog=new Thread(delegate(){Thread.Sleep(25000);Environment.Exit(1);});
        watchdog.IsBackground=true;
        watchdog.Start();
    }
    [System.Runtime.InteropServices.DllImport("kernel32.dll",CharSet=System.Runtime.InteropServices.CharSet.Unicode,SetLastError=true)]
    static extern Microsoft.Win32.SafeHandles.SafeFileHandle CreateFile(string path,uint access,int share,IntPtr security,int disposition,int flags,IntPtr template);
    internal static string Receive(string nonce){
        var timer=Stopwatch.StartNew();
        while(true){
            // Local pipe, read-only handle, SECURITY_SQOS_PRESENT | SECURITY_ANONYMOUS.
            using(var h=CreateFile(@"\\.\pipe\"+Prefix+nonce,0x80000000,0,IntPtr.Zero,3,0x100000,IntPtr.Zero)){
            if(h.IsInvalid){
                int error=System.Runtime.InteropServices.Marshal.GetLastWin32Error();
                if((error!=2 && error!=231)||timer.ElapsedMilliseconds>9000)throw new System.ComponentModel.Win32Exception(error);
                Thread.Sleep(100);
                continue;
            }
            using(var pipe=new FileStream(h,FileAccess.Read))
            using(var reader=new StreamReader(pipe,Encoding.UTF8)){
                var json=new StringBuilder();char[] buf=new char[4096];int n;
                while((n=reader.Read(buf,0,buf.Length))>0){
                    if(json.Length+n>2000000)throw new IOException();
                    json.Append(buf,0,n);
                }
                return json.ToString();
            }
            }
        }
    }
    static int Main(string[] args){
        try {
            if(args.Length!=2)return 2;
            if(args[0]=="--service"){
                Run(new Diagnostics(new SecurityIdentifier(args[1])));
                return 0;
            }
            if(!Report.Known(args[1]))return 2;
            Console.OutputEncoding=new UTF8Encoding(false);
            if(args[0]=="--local"){Console.Write(Report.Read(args[1]));return 0;}
            if(args[0]!="--admin")return 2;
            string nonce=Guid.NewGuid().ToString("N");
            var start=new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,"sc.exe"),
                "start "+NameOfService+" "+args[1]+" "+nonce){
                UseShellExecute=true,Verb="runas",WorkingDirectory=Environment.SystemDirectory,WindowStyle=ProcessWindowStyle.Hidden};
            using(var p=Process.Start(start)){
                if(!p.WaitForExit(7000) || p.ExitCode!=0)return 3;
            }
            Console.Write(Receive(nonce));
            return 0;
        }catch(System.ComponentModel.Win32Exception e){return e.NativeErrorCode==1223?4:5;}
        catch(Exception){return 5;}
    }
}
