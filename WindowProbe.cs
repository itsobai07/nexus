// One window, one request. Only accessibility patterns, no global input or clipboard.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Automation;

class WindowProbe {
    public class Item {
        public string name,role,key,op,area;
        public double[] box;
        public bool full;   // holds exactly the text NYX typed before
        public bool page;   // inside the web page, not a part of the browser itself
        public bool Same(Item other) {
            return other!=null && key==other.key && name==other.name && role==other.role && op==other.op && area==other.area && box.SequenceEqual(other.box);
        }
    }
    public class Change { public Item item; public string text; }
    public class Request { public bool capture,browser,small,dialog; public long hw; public int pid; public string id,title; public Change action; public string[] keys,known; }
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd,out int pid);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr hwnd,StringBuilder buf,int size);
    [DllImport("user32.dll")] static extern bool IsChild(IntPtr parent,IntPtr child);
    [DllImport("user32.dll")] static extern IntPtr SendMessageTimeoutW(IntPtr hwnd,uint msg,
        IntPtr wp,IntPtr lp,uint flags,uint ms,out IntPtr result);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr hwnd,IntPtr hdc,uint flags);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(
        IntPtr hwnd,uint objectId,ref Guid iid,out IntPtr accessible);
    static void PrepareBrowser(IntPtr hwnd){
        // Request the selected window's accessibility client before the first
        // traversal. Chromium may start publishing controls only on demand.
        Guid iid=new Guid("618736E0-3C3D-11CF-810C-00AA00389B71");
        IntPtr client;
        if(AccessibleObjectFromWindow(hwnd,0xFFFFFFFC,ref iid,out client)==0 && client!=IntPtr.Zero)
            Marshal.Release(client);
    }
    static System.Windows.Rect bounds;
    static double[] Box(System.Windows.Rect r){
        return new double[]{(r.X-bounds.X)/bounds.Width,(r.Y-bounds.Y)/bounds.Height,
            r.Width/bounds.Width,r.Height/bounds.Height}.Select(v=>Math.Round(100*v,3)).ToArray();
    }
    static string Capture(){
        int w=(int)bounds.Width,h=(int)bounds.Height;
        if(w<16 || h<16 || (long)w*h>20000000)throw new InvalidOperationException();
        // Only ask the selected window to paint. Never copy pixels from the desktop.
        using(var raw=new Bitmap(w,h,PixelFormat.Format24bppRgb)){
            using(var g=Graphics.FromImage(raw)){
                var dc=g.GetHdc();
                try{if(!PrintWindow(new IntPtr(req.hw),dc,2))throw new InvalidOperationException();}
                finally{g.ReleaseHdc(dc);}
            }
            bool varied=false;
            for(int y=0;y<h && !varied;y+=Math.Max(1,h/50))
                for(int x=0;x<w;x+=Math.Max(1,w/50))
                    if(raw.GetPixel(x,y)!=raw.GetPixel(0,0)){varied=true;break;}
            if(!varied)throw new InvalidOperationException();
            double scale=Math.Min(1,(req.small?1280.0:1600.0)/Math.Max(w,h));
            // For the AI over a slow line: a tenth of the size, and every letter can still be read.
            if(req.small)using(var small=new Bitmap(Math.Max(1,(int)(w*scale)),Math.Max(1,(int)(h*scale)),PixelFormat.Format24bppRgb))using(var output=new MemoryStream()){
                using(var g=Graphics.FromImage(small)){g.InterpolationMode=System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;g.DrawImage(raw,0,0,small.Width,small.Height);}
                var how=new EncoderParameters(1);how.Param[0]=new EncoderParameter(System.Drawing.Imaging.Encoder.Quality,72L);
                small.Save(output,ImageCodecInfo.GetImageEncoders().First(e=>e.MimeType=="image/jpeg"),how);
                return "data:image/jpeg;base64,"+Convert.ToBase64String(output.ToArray());
            }
            for(int i=0;i<9;i++,scale*=.8){
                using(var small=new Bitmap(raw,Math.Max(1,(int)(w*scale)),Math.Max(1,(int)(h*scale))))
                using(var output=new MemoryStream()){
                    small.Save(output,ImageFormat.Png);
                    if(output.Length<449900)return "data:image/png;base64,"+Convert.ToBase64String(output.ToArray());
                }
            }
        }
        throw new InvalidOperationException();
    }
    static string Area(System.Windows.Rect rect){
        if(bounds.IsEmpty || bounds.Width<=0 || bounds.Height<=0)return "";
        double x=(rect.X+rect.Width/2-bounds.X)/bounds.Width;
        double y=(rect.Y+rect.Height/2-bounds.Y)/bounds.Height;
        return (y<.33?"top":y>.67?"bottom":"middle")+" "+(x<.33?"left":x>.67?"right":"center");
    }
    static Request req;
    static List<Item> items=new List<Item>();
    static List<string> lines=new List<string>();
    // Text beyond its limit is dropped. Only a limit that can hide a control
    // makes the view partial.
    const int TextLimit=100,ControlLimit=800;
    static bool partial,moreText;
    static AutomationElement match;
    static int matches;
    static string stage="start";
    static void CheckWindow(){
        int pid;
        IntPtr hw=new IntPtr(req.hw);
        GetWindowThreadProcessId(hw,out pid);
        var title=new StringBuilder(1024);
        GetWindowText(hw,title,title.Capacity);
        if(pid!=req.pid || !IsWindowVisible(hw) || IsIconic(hw) || title.ToString()!=req.title)
            throw new InvalidOperationException();
        using(var p=Process.GetProcessById(pid)){
            if(req.id!=pid+"-"+p.StartTime.ToFileTimeUtc()+"-"+req.hw)throw new InvalidOperationException();
        }
    }
    static string Identity(AutomationElement el,AutomationElement.AutomationElementInformation c){
        var id=el.GetRuntimeId();
        if(id==null || id.Length==0)throw new InvalidOperationException();
        return String.Join(".",id.Select(n=>n.ToString()))+"|"+c.ProcessId+"|"+c.AutomationId+"|"+c.ClassName;
    }
    static bool Has(AutomationElement el,AutomationPattern pattern,bool live,out object value){
        return live?el.TryGetCurrentPattern(pattern,out value):el.TryGetCachedPattern(pattern,out value);
    }
    // The same rules read the batch and recheck the live control before an action.
    static Item Describe(AutomationElement el,bool live){
        var c=live?el.Current:el.Cached;
        if(c.IsPassword || c.IsOffscreen || !c.IsEnabled || c.BoundingRectangle.IsEmpty)return null;
        var type=c.ControlType;
        string label=(c.Name??"").Trim();
        if(label.Length>180 || label.Any(Char.IsControl))return null;
        object value;
        string op="";
        bool full=false;
        bool tile=req.browser && Tiles.Contains(type);
        if(type==ControlType.Edit || type==ControlType.Document || ((req.browser || req.dialog) && type==ControlType.ComboBox)){
            if(!Has(el,ValuePattern.Pattern,live,out value))return null;
            var field=live?((ValuePattern)value).Current:((ValuePattern)value).Cached;
            if(field.IsReadOnly)return null;
            full=!String.IsNullOrWhiteSpace(field.Value);
            // In a question of the app the fields hold settings such as a file name or a size, not his own words.
            if(full && !req.dialog && !Own(field.Value))return null;
            if(type==ControlType.Document)label="Editor";
            if(String.IsNullOrEmpty(label))return null;
            op="fill";
        } else if(label.Length==0)return null;
        else if(tile && Has(el,InvokePattern.Pattern,live,out value))op="invoke";
        else if((type==ControlType.TabItem || tile) && Has(el,SelectionItemPattern.Pattern,live,out value)){
            var choice=(SelectionItemPattern)value;
            if(live?choice.Current.IsSelected:choice.Cached.IsSelected)return null;
            op="select";
        } else if(type==ControlType.MenuItem && Has(el,ExpandCollapsePattern.Pattern,live,out value)
                  && (live?((ExpandCollapsePattern)value).Current:((ExpandCollapsePattern)value).Cached).ExpandCollapseState==ExpandCollapseState.Collapsed)op="expand";
        else if((type==ControlType.Button || type==ControlType.MenuItem || type==ControlType.Hyperlink)
                && Has(el,InvokePattern.Pattern,live,out value))op="invoke";
        else return null;
        return new Item {name=label,box=Box(c.BoundingRectangle),area=Area(c.BoundingRectangle),role=type.ProgrammaticName.Substring("ControlType.".Length),key=Identity(el,c),op=op,full=full};
    }
    static readonly ControlType[] Tiles={ControlType.ListItem,ControlType.DataItem,ControlType.Group,ControlType.Custom};
    static readonly ControlType[] Kinds={ControlType.Edit,ControlType.Document,ControlType.ComboBox,ControlType.Button,
        ControlType.MenuItem,ControlType.Hyperlink,ControlType.TabItem,ControlType.Text,ControlType.StatusBar,ControlType.ProgressBar};
    // Fetch every useful element and its details in one request. Walking a web page
    // element by element needs thousands of requests and takes seconds.
    static AutomationElementCollection Fetch(AutomationElement root){
        var kinds=(req.browser?Kinds.Concat(Tiles):Kinds)
            .Select(k=>(Condition)new PropertyCondition(AutomationElement.ControlTypeProperty,k)).ToArray();
        var wanted=new AndCondition(new PropertyCondition(AutomationElement.IsOffscreenProperty,false),new OrCondition(kinds));
        var batch=new CacheRequest();
        batch.TreeFilter=req.browser?Automation.RawViewCondition:Automation.ControlViewCondition;
        foreach(var p in new AutomationProperty[]{AutomationElement.NameProperty,AutomationElement.ControlTypeProperty,
            AutomationElement.IsPasswordProperty,AutomationElement.IsOffscreenProperty,AutomationElement.IsEnabledProperty,
            AutomationElement.BoundingRectangleProperty,AutomationElement.ProcessIdProperty,AutomationElement.AutomationIdProperty,
            AutomationElement.ClassNameProperty,ValuePattern.ValueProperty,ValuePattern.IsReadOnlyProperty,
            SelectionItemPattern.IsSelectedProperty,ExpandCollapsePattern.ExpandCollapseStateProperty,
            RangeValuePattern.ValueProperty,RangeValuePattern.MinimumProperty,RangeValuePattern.MaximumProperty})batch.Add(p);
        foreach(var p in new AutomationPattern[]{InvokePattern.Pattern,ValuePattern.Pattern,SelectionItemPattern.Pattern,
            ExpandCollapsePattern.Pattern,RangeValuePattern.Pattern})batch.Add(p);
        using(batch.Activate())return root.FindAll(TreeScope.Descendants,wanted);
    }
    static void Read(AutomationElement root){
        items.Clear();lines.Clear();partial=moreText=false;match=null;matches=0;
        // Window caption buttons belong to Windows, not to the page or app content.
        var caption=root.FindFirst(TreeScope.Children,new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.TitleBar));
        var captionKeys=new HashSet<string>();
        if(caption!=null)foreach(AutomationElement part in caption.FindAll(TreeScope.Subtree,Condition.TrueCondition))
            captionKeys.Add(String.Join(".",part.GetRuntimeId().Select(n=>n.ToString())));
        var all=Fetch(root).Cast<AutomationElement>().ToArray();
        // Text inside a password field or a button is part of that control. Never list it.
        var owned=all.Where(e=>e.Cached.IsPassword || e.Cached.ControlType==ControlType.Edit || e.Cached.ControlType==ControlType.Button)
            .Select(e=>e.Cached.BoundingRectangle).Where(r=>!r.IsEmpty).ToArray();
        // The largest document of a browser window is the web page. Only its own parts count, because the browser also draws buttons over it.
        var page=new HashSet<string>();
        if(req.browser){
            var web=all.Where(e=>e.Cached.ControlType==ControlType.Document && !e.Cached.BoundingRectangle.IsEmpty
                    && !(e.Cached.ClassName??"").EndsWith("WebView"))   // Chrome's own hollow frame has the same size
                .OrderByDescending(e=>e.Cached.BoundingRectangle.Width*e.Cached.BoundingRectangle.Height).FirstOrDefault();
            if(web!=null)foreach(AutomationElement part in Fetch(web))page.Add(String.Join(".",part.GetRuntimeId().Select(n=>n.ToString())));
        }
        foreach(var node in all){
            var c=node.Cached;
            var r=c.BoundingRectangle;
            if(c.IsPassword || captionKeys.Contains(String.Join(".",node.GetRuntimeId().Select(n=>n.ToString()))))continue;
            if(c.ControlType==ControlType.ProgressBar){
                object value;
                if(node.TryGetCachedPattern(RangeValuePattern.Pattern,out value)){
                    var range=((RangeValuePattern)value).Cached;
                    if(range.Maximum>range.Minimum && range.Value>=range.Minimum && range.Value<=range.Maximum)
                        AddText("Progress "+Math.Round(100*(range.Value-range.Minimum)/(range.Maximum-range.Minimum))+"%");
                }
            } else if(c.ControlType==ControlType.Text || c.ControlType==ControlType.StatusBar){
                string text=(c.Name??"").Trim();
                if(text.Length>0 && text.Length<=400 && (r.IsEmpty || !owned.Any(o=>o.Contains(r))))AddText(text);
            } else {
                var item=Describe(node,false);
                if(item==null)continue;
                item.page=page.Contains(String.Join(".",node.GetRuntimeId().Select(n=>n.ToString())));
                if(items.Count>=ControlLimit){partial=true;return;}
                items.Add(item);
                if(req.action!=null && item.Same(req.action.item)){match=node;matches++;}
            }
        }
    }
    static void AddText(string text){
        if(lines.Contains(text))return;
        if(lines.Count<TextLimit)lines.Add(text);else moreText=true;
    }
    // Editors on web pages change line breaks and spaces, never the words.
    static string Words(string text){
        return String.Join(" ",(text??"").Replace("\u200b","").Replace("\ufeff","").Split((char[])null,StringSplitOptions.RemoveEmptyEntries));
    }
    // Only a text that is still exactly what NYX typed may be replaced. Anything the user wrote stays.
    static bool Own(string text){return req.known!=null && req.known.Any(k=>Words(k)==Words(text));}
    static string Apply(){
        if(matches!=1 || !req.action.item.Same(Describe(match,true)))throw new InvalidOperationException();
        CheckWindow();
        string op=req.action.item.op;
        Func<bool> verify;
        if(op=="fill"){
            var field=(ValuePattern)match.GetCurrentPattern(ValuePattern.Pattern);
            if(match.Current.IsPassword || field.Current.IsReadOnly || !String.IsNullOrWhiteSpace(field.Current.Value) && !req.dialog && !Own(field.Current.Value)
               || String.IsNullOrWhiteSpace(req.action.text) || req.action.text.Length>3000)throw new InvalidOperationException();
            field.SetValue(req.action.text);
            string wanted=Words(req.action.text);
            verify=()=>Words(field.Current.Value)==wanted;
        } else if(op=="select"){
            var tab=(SelectionItemPattern)match.GetCurrentPattern(SelectionItemPattern.Pattern);
            tab.Select();
            verify=()=>tab.Current.IsSelected;
        } else if(op=="expand"){
            var menu=(ExpandCollapsePattern)match.GetCurrentPattern(ExpandCollapsePattern.Pattern);
            menu.Expand();
            verify=()=>menu.Current.ExpandCollapseState==ExpandCollapseState.Expanded;
        } else if(op=="invoke"){
            // The Win32 UIA button proxy requires foreground focus. Dispatch once
            // to the reviewed native child instead, without moving keyboard focus.
            var c=match.Current;
            var child=new IntPtr(c.NativeWindowHandle);
            if(c.ControlType==ControlType.Button && child!=IntPtr.Zero &&
               (c.ClassName=="Button" || c.ClassName.StartsWith("WindowsForms10.BUTTON."))){
                int owner;
                IntPtr result;
                GetWindowThreadProcessId(child,out owner);
                if(owner!=req.pid || !IsChild(new IntPtr(req.hw),child) ||
                   !req.action.item.Same(Describe(AutomationElement.FromHandle(child),true)))
                    throw new InvalidOperationException();
                if(SendMessageTimeoutW(child,0x00F5,IntPtr.Zero,IntPtr.Zero,2,900,out result)==IntPtr.Zero)
                    return "sent";
            }else ((InvokePattern)match.GetCurrentPattern(InvokePattern.Pattern)).Invoke();
            // A dispatched click is not proof of a completed transaction.
            verify=()=>!match.Current.IsEnabled || match.Current.Name!=req.action.item.name;
        } else throw new InvalidOperationException();
        // A busy page can answer late or fail one look. Looking again is safe, typing again is not.
        for(int i=0;i<(op=="fill"?30:10);i++){
            try{if(verify())return "verified";}catch(Exception){}
            Thread.Sleep(70);
        }
        return "sent";
    }
    // Presses digits and signs in the Windows Calculator. Any other program or button name is refused.
    static readonly HashSet<string> CalculatorKeys=new HashSet<string>{"Zero","One","Two","Three","Four","Five","Six","Seven","Eight","Nine",
        "Plus","Minus","Multiply by","Divide by","Decimal separator","Clear","Equals"};
    static void Press(AutomationElement root){
        if(req.keys.Length>40 || !req.keys.All(k=>CalculatorKeys.Contains(k)))throw new InvalidOperationException();
        var found=new Dictionary<string,InvokePattern>();
        foreach(var key in req.keys.Distinct()){
            var hits=root.FindAll(TreeScope.Descendants,new AndCondition(
                new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Button),
                new PropertyCondition(AutomationElement.NameProperty,key)));
            if(hits.Count!=1 || Process.GetProcessById(hits[0].Current.ProcessId).ProcessName!="CalculatorApp")throw new InvalidOperationException();
            found[key]=(InvokePattern)hits[0].GetCurrentPattern(InvokePattern.Pattern);
        }
        foreach(var key in req.keys){CheckWindow();found[key].Invoke();Thread.Sleep(30);}
        Thread.Sleep(150);
    }
    [MTAThread] public static void Main(){
        Console.OutputEncoding=new UTF8Encoding(false);
        var json=new JavaScriptSerializer();
        try{
            SetProcessDPIAware();
            req=json.Deserialize<Request>(Console.In.ReadToEnd());
            stage="check";
            CheckWindow();
            if(req.browser)PrepareBrowser(new IntPtr(req.hw));
            var root=AutomationElement.FromHandle(new IntPtr(req.hw));
            if(root.Current.ProcessId!=req.pid)throw new InvalidOperationException();
            bounds=root.Current.BoundingRectangle;
            if(bounds.IsEmpty || bounds.Width<=0 || bounds.Height<=0)throw new InvalidOperationException();
            stage="read";
            string image=req.capture?Capture():null;
            // Chromium can publish its accessibility tree after the first query.
            // Retry enumeration only, before any approved action is dispatched.
            for(int i=0;;i++){
                // A page that is still changing can fail one read. Reading again is safe, acting again is not.
                try{Read(root);}
                catch(Exception){if(i>=2)throw;Thread.Sleep(250);CheckWindow();continue;}
                if(!req.browser || i==2 || partial || (req.action==null?items.Count>0:matches>0))break;
                Thread.Sleep(180);
                CheckWindow();
            }
            if(root.Current.BoundingRectangle!=bounds)throw new InvalidOperationException();
            CheckWindow();
            if(req.keys!=null){stage="press";Press(root);Read(root);}
            if(req.action==null)Console.Write(json.Serialize(new {items,lines,partial,moreText,image}));
            else {stage="act";Console.Write(json.Serialize(new {result=Apply()}));}
        }catch(Exception ex){Console.Write(json.Serialize(new {error=true,stage,type=ex.GetType().Name}));}
    }
}
