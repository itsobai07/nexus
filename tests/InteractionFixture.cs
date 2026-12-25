// Test-owned controls only. No activation, external links or file writes.
using System;
using System.Drawing;
using System.Windows.Forms;
using System.Threading;
using System.Diagnostics;

class InteractionFixture : Form {
    protected override bool ShowWithoutActivation { get { return true; } }
    [STAThread] static void Main(string[] args){
        var app=new InteractionFixture {Text="NYX accessibility fixture",ShowInTaskbar=false,
            StartPosition=FormStartPosition.Manual,Location=new Point(12,12),ClientSize=new Size(350,130)};
        var button=new Button {Text="Next",Left=15,Top=10};
        var field=new TextBox {AccessibleName="Search",Top=43,Left=15,Width=180};
        var label=new Label {Text="Error 503",Top=74,Left=15,Width=200};
        var secret=new TextBox {AccessibleName="Protected",Top=97,Left=15,UseSystemPasswordChar=true,Text="masked"};
        button.Click+=(sender,e)=>{
            if(button.Text=="Next"){
                button.Text="Open Omar profile";button.Width=160;label.Text="Page two";
            }else{
                button.Text="Done";label.Text="Fixture chosen";
            }
        };
        // Optional busy page. These labels are read before the real controls.
        int extra=args.Length>0?int.Parse(args[0]):0;
        for(int i=0;i<extra;i++)app.Controls.Add(new Label {Text="Mail subject "+i,
            Left=200+(i%10)*14,Top=2+(i/10)*2,Width=13,Height=2});
        app.Controls.AddRange(new Control[]{button,field,label,secret});
        app.Shown+=(s,e)=>{
            Console.WriteLine(app.Handle.ToInt64()+" "+Process.GetCurrentProcess().StartTime.ToFileTimeUtc());
            var thread=new Thread(()=>{
                Console.ReadLine();
                app.BeginInvoke(new Action(()=>app.Close()));
            });
            thread.IsBackground=true;
            thread.Start();
        };
        var timer=new System.Windows.Forms.Timer{Interval=30000};
        timer.Tick+=(s,e)=>app.Close();
        timer.Start();
        Application.Run(app);
    }
}
