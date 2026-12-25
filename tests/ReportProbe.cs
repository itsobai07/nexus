// Test-only entry point. Uses a fabricated report and the real one-way pipe under the current account.
using System;
using System.Security.Principal;
using System.Threading;
class Probe {
    static int Main(string[] args){
        var sid=WindowsIdentity.GetCurrent().User;
        var acl=Diagnostics.Policy(sid);
        bool read=false,network=false;
        if(!acl.AreAccessRulesProtected)return 10;
        foreach(System.IO.Pipes.PipeAccessRule rule in acl.GetAccessRules(true,true,typeof(SecurityIdentifier))){
            var who=(SecurityIdentifier)rule.IdentityReference;
            if(who.IsWellKnown(WellKnownSidType.NetworkSid) && rule.AccessControlType==System.Security.AccessControl.AccessControlType.Deny)network=true;
            if(who.Equals(sid) && rule.AccessControlType==System.Security.AccessControl.AccessControlType.Allow){
                if((rule.PipeAccessRights & (System.IO.Pipes.PipeAccessRights.WriteData | System.IO.Pipes.PipeAccessRights.CreateNewInstance))!=0)return 11;
                read=(rule.PipeAccessRights & System.IO.Pipes.PipeAccessRights.ReadData)!=0;
            }
        }
        if(!read||!network)return 12;
        if(Report.Known("hardware && anything") || !Report.Known("hardware"))return 1;
        if(args.Length==1 && args[0]=="--policy"){Console.WriteLine("OK");return 0;}
        string nonce=Guid.NewGuid().ToString("N");
        Exception failure=null;
        Thread server=new Thread(delegate(){
            try {Diagnostics.Serve("hardware",nonce,WindowsIdentity.GetCurrent().User);}
            catch(Exception e){failure=e;Console.Error.WriteLine(e);}
        });
        server.IsBackground=true;
        server.Start();
        if(server.Join(350) && failure!=null)return 3;
        string result;
        try{result=Diagnostics.Receive(nonce);}
        catch(System.ComponentModel.Win32Exception e){Console.Error.WriteLine(e.Message);return 6;}
        catch(Exception e){Console.Error.WriteLine(e.GetType().Name);return 7;}
        server.Join();
        if(failure!=null)throw failure;
        if(result!="fixture:"+new string('x',100000))return 2;
        Console.WriteLine("OK");
        return 0;
    }
}
