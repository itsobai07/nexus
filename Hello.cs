// Asks Windows Hello who is there. Windows shows its own dialog and checks the face or PIN itself.
// This program only learns the answer and prints one word. It never sees a picture or a PIN.
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;

[ComImport,Guid("39E050C3-4E74-441A-8DC0-B81104DF949C"),InterfaceType(ComInterfaceType.InterfaceIsIInspectable)]
interface IForWindow {
    IntPtr RequestVerificationForWindowAsync(IntPtr window,[MarshalAs(UnmanagedType.HString)] string message,[In] ref Guid riid);
}
[ComImport,Guid("AF4F3F91-564C-4DDC-B8B5-973447627C65"),InterfaceType(ComInterfaceType.InterfaceIsIInspectable)]
interface IVerifier {
    IntPtr CheckAvailabilityAsync();
    IntPtr RequestVerificationAsync([MarshalAs(UnmanagedType.HString)] string message);
}
[ComImport,Guid("00000036-0000-0000-C000-000000000046"),InterfaceType(ComInterfaceType.InterfaceIsIInspectable)]
interface IAsyncInfo {
    uint Id{get;} int Status{get;} int ErrorCode{get;} void Cancel(); void Close();
}
static class Hello {
    [DllImport("api-ms-win-core-winrt-l1-1-0.dll",PreserveSig=false)]
    static extern void RoGetActivationFactory([MarshalAs(UnmanagedType.HString)] string name,[In] ref Guid iid,[MarshalAs(UnmanagedType.IInspectable)] out object factory);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int Results(IntPtr self,out int value);
    static object Factory(Type type){
        Guid iid=type.GUID;object found;
        RoGetActivationFactory("Windows.Security.Credentials.UI.UserConsentVerifier",ref iid,out found);
        return found;
    }
    static int Wait(IntPtr operation,int seconds){
        IAsyncInfo info=(IAsyncInfo)Marshal.GetObjectForIUnknown(operation);
        Stopwatch clock=Stopwatch.StartNew();
        while(info.Status==0){
            if(clock.Elapsed.TotalSeconds>seconds){info.Cancel();return -1;}
            Thread.Sleep(40);
        }
        if(info.Status!=1)return -1;
        // IInspectable has six entries, then put_Completed, get_Completed and GetResults.
        IntPtr entry=Marshal.ReadIntPtr(Marshal.ReadIntPtr(operation),8*IntPtr.Size);
        int value;
        int code=((Results)Marshal.GetDelegateForFunctionPointer(entry,typeof(Results)))(operation,out value);
        return code==0?value:-1;
    }
    static int Main(string[] args){
        try{
            if(args.Length==1&&args[0]=="check"){
                int state=Wait(((IVerifier)Factory(typeof(IVerifier))).CheckAvailabilityAsync(),5);
                Console.Write(state==0?"ready":state==2?"unset":state==3?"blocked":state==4?"busy":"missing");
                return 0;
            }
            if(args.Length!=2||args[0]!="ask"){Console.Write("error");return 2;}
            Guid result=new Guid("FD596FFD-2318-558F-9DBE-D21DF43764A5");
            const string message="NEXUS wants to know that it is you.";
            IntPtr operation;
            try{operation=((IForWindow)Factory(typeof(IForWindow))).RequestVerificationForWindowAsync(new IntPtr(long.Parse(args[1])),message,ref result);}
            // Some Windows versions only accept a window of the same program. The dialog then appears by itself.
            catch(Exception){operation=((IVerifier)Factory(typeof(IVerifier))).RequestVerificationAsync(message);}
            int answer=Wait(operation,75);
            Console.Write(answer==0?"yes":answer==6?"canceled":answer==5?"retries":answer==4?"busy":answer==3?"blocked":answer==2?"unset":answer==1?"missing":"timeout");
            return 0;
        }catch(Exception e){Console.Write("error "+e.GetType().Name);return 1;}
    }
}
