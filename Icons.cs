// Reads the real picture of an app from Windows, the same one the Start menu shows. Nothing is downloaded.
// Each input line is a shell path. Each output line is a PNG in base64, or empty.
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;

[ComImport,Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IShellItemImageFactory { [PreserveSig] int GetImage(SIZE size,int flags,out IntPtr bitmap); }
[StructLayout(LayoutKind.Sequential)] struct SIZE { public int x,y; public SIZE(int a){x=y=a;} }
[StructLayout(LayoutKind.Sequential)] struct BITMAP { public int type,width,height,stride; public short planes,bits; public IntPtr data; }
static class Icons {
    [DllImport("shell32.dll",CharSet=CharSet.Unicode)] static extern int SHCreateItemFromParsingName(string path,IntPtr context,[In] ref Guid iid,[MarshalAs(UnmanagedType.Interface)] out IShellItemImageFactory item);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr o);
    [DllImport("gdi32.dll")] static extern int GetObject(IntPtr o,int size,out BITMAP b);
    static string Picture(string path){
        Guid iid=typeof(IShellItemImageFactory).GUID;IShellItemImageFactory item;IntPtr handle;
        if(SHCreateItemFromParsingName(path,IntPtr.Zero,ref iid,out item)!=0)return "";
        // 4 = the icon and never a preview of the file.
        if(item.GetImage(new SIZE(96),4,out handle)!=0)return "";
        try{
            BITMAP b;GetObject(handle,Marshal.SizeOf(typeof(BITMAP)),out b);
            if(b.bits!=32||b.data==IntPtr.Zero)return "";
            using(Bitmap raw=new Bitmap(b.width,b.height,b.stride,PixelFormat.Format32bppPArgb,b.data))using(Bitmap copy=new Bitmap(b.width,b.height,PixelFormat.Format32bppArgb))using(MemoryStream m=new MemoryStream()){
                using(Graphics g=Graphics.FromImage(copy))g.DrawImage(raw,0,0,b.width,b.height);
                // Windows keeps these pictures upside down.
                copy.RotateFlip(RotateFlipType.RotateNoneFlipY);
                copy.Save(m,ImageFormat.Png);return Convert.ToBase64String(m.ToArray());
            }
        }finally{DeleteObject(handle);}
    }
    [STAThread] static int Main(){
        string line;
        while((line=Console.In.ReadLine())!=null){string picture="";try{picture=Picture(line);}catch(Exception){}Console.Out.WriteLine(picture);}
        return 0;
    }
}
