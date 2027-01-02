using System;
using System.IO;
using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;
using System.Threading.Tasks;
using Microsoft.Win32;

sealed class Setup : Form {
    static readonly Color Pine = Color.FromArgb(6,73,65);
    const string Key = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\DanielPro.APKit";
    readonly Panel page = new Panel();
    readonly Button next = new Button(), back = new Button();
    readonly Label title = new Label(), stage = new Label();
    readonly TextBox folder = new TextBox();
    readonly CheckBox shortcut = new CheckBox(), launch = new CheckBox();
    readonly CheckBox updates = new CheckBox();
    readonly string existing=Installed();
    readonly string previous=Previous();
    string backup;
    static string Previous(){
        using(var k=Registry.CurrentUser.OpenSubKey(Key))
            return k==null?null:k.GetValue("DisplayVersion") as string;
    }
    int step;
    bool busy;
    static string Self {get {return Application.ExecutablePath;}}
    static string App(string dir){return Path.Combine(dir,"APKit.exe");}
    static string Link(string dir){return Path.Combine(dir,"APKit.lnk");}
    static string Programs {get{return Environment.GetFolderPath(Environment.SpecialFolder.Programs);}}
    static string Desk {get{return Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);}}
    static string Here {get{return Path.GetDirectoryName(Self);}}
    static string Installed(){
        using(var k=Registry.CurrentUser.OpenSubKey(Key))
            return k==null?null:k.GetValue("InstallLocation") as string;
    }
    static void CreateLink(string parent,string dir) {
        if(File.Exists(Link(parent)))return;
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic lnk=shell.CreateShortcut(Link(parent));
        lnk.TargetPath=App(dir);
        lnk.WorkingDirectory=dir;
        lnk.Description="APKit 0.2.11 • DanielPro";
        lnk.Save();
    }
    static void RemoveLink(string parent,string dir) {
        if(!File.Exists(Link(parent)))return;
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic lnk=shell.CreateShortcut(Link(parent));
        if(System.Text.RegularExpressions.Regex.IsMatch((string)lnk.Description,@"^APKit \d+\.\d+\.\d+ • DanielPro$") && string.Equals(lnk.TargetPath,App(dir),StringComparison.OrdinalIgnoreCase))File.Delete(Link(parent));
    }
    static string Uninstaller(string dir){return Path.Combine(dir,"APKit-Remover.exe");}
    static void Register(string dir,bool desktop) {
        File.Copy(Self,Uninstaller(dir),false);
        using(var k=Registry.CurrentUser.CreateSubKey(Key)){
            k.SetValue("DisplayName","APKit");
            k.SetValue("DisplayVersion","0.2.11");
            k.SetValue("Publisher","DanielPro");
            k.SetValue("DisplayIcon",App(dir));
            k.SetValue("InstallLocation",dir);
            k.SetValue("UninstallString","\""+Uninstaller(dir)+"\" --remove");
        }
        CreateLink(Programs,dir);
        if(desktop)CreateLink(Desk,dir);
    }
    static bool Same(string x,string y){return String.Equals(x,y,StringComparison.OrdinalIgnoreCase);}
    static void Uninstall() {
        var dir=Installed();
        if(dir==null || !Same(Self,Uninstaller(dir)))return;
        if(MessageBox.Show("Retirar o APKit e os atalhos? Os ficheiros pessoais serão preservados.","APKit",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return;
        if(Payload.Run(new[]{"remove",dir})!=0) {
            MessageBox.Show("Feche o APKit e confirme que o ZIP verificado continua na pasta.","APKit");
            return;
        }
        RemoveLink(Programs,dir);
        RemoveLink(Desk,dir);
        Registry.CurrentUser.DeleteSubKey(Key,false);
        MessageBox.Show("Aplicação removida. Pode apagar o ficheiro APKit-Remover.exe que ficou na pasta.","APKit");
    }
    static float scale = 1;
    static int Px(int n) { return (int)Math.Round(n * scale); }
    [STAThread] static void Main(string[] args) {
        Application.EnableVisualStyles();
        using (var screen = Graphics.FromHwnd(IntPtr.Zero))
            scale = Math.Min(screen.DpiX / 96f, Math.Min(Screen.PrimaryScreen.WorkingArea.Width / 730f,
                                                       Screen.PrimaryScreen.WorkingArea.Height / 470f));
        Application.SetCompatibleTextRenderingDefault(false);
        try {
            if(args.Length==1 && args[0]=="--remove"){Uninstall();return;}
            Application.Run(new Setup());
        } catch(Exception e){MessageBox.Show(e.Message,"APKit",MessageBoxButtons.OK,MessageBoxIcon.Error);}
    }
    static T Place<T>(Control panel,T c,string caption,int x,int y,int w,int h) where T:Control {
        c.Text=caption;
        c.SetBounds(Px(x),Px(y),Px(w),Px(h));
        panel.Controls.Add(c);
        return c;
    }
    public Setup(){
        Text="APKit   /   Instalação";
        Icon=Icon.ExtractAssociatedIcon(Self);
        StartPosition=FormStartPosition.CenterScreen;
        FormBorderStyle=FormBorderStyle.FixedDialog;
        MaximizeBox=false;
        AutoScaleMode=AutoScaleMode.None;
        Font=new Font("Segoe UI",13.33f*scale,GraphicsUnit.Pixel);
        ClientSize=new Size(Px(700),Px(416));
        ForeColor=Pine;
        BackColor=Color.FromArgb(253,252,245);
        Place(this,new Cover(),"",0,0,202,416);
        Place(this,stage,"",232,36,425,27).ForeColor=Color.FromArgb(115,78,5);
        Place(this,title,"",230,65,448,48).Font=new Font("Segoe UI",24f*scale,FontStyle.Bold,GraphicsUnit.Pixel);
        Place(this,page,"",234,124,435,190);
        Place(this,back,"Voltar",382,345,120,42);
        Place(this,next,"Avançar",518,345,150,42);
        next.BackColor=Pine;next.ForeColor=Color.White;
        next.FlatStyle=back.FlatStyle=FlatStyle.Flat;
        next.FlatAppearance.BorderSize=0;
        back.Click+=(s,e)=>ShowStep(step-1);
        next.Click+=(s,e)=>Advance();
        AcceptButton=next;
        FormClosing+=(s,e)=>{if(busy)e.Cancel=true;};
        folder.Text=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","APKit");
        launch.Checked=true;
        if(existing!=null){
            Text="APKit   /   Actualização";
            folder.Text=existing;
        }
        ShowStep(existing==null?0:2);
    }
    void Note(string text){Place(page,new Label(),text,0,0,434,105);}
    void ShowStep(int n){
        step=n;
        page.Controls.Clear();
        title.Text=new[]{"Bem-vindo ao APKit","Destino e atalhos","Tudo pronto?","A instalar…","Instalação concluída"}[step];
        stage.Text="0"+(step+1)+"   /   05      APKit 0.2.11";
        back.Visible=existing==null && (n==1 || n==2);
        next.Enabled=n!=3;
        next.Text=n==2?"Instalar":n==4?"Concluir":"Avançar";
        if(existing!=null){
            title.Text=n==2?"Actualizar o APKit":n==3?"A actualizar…":"Actualização concluída";
            stage.Text="APKit  "+previous+"   →   0.2.11";
            if(n==2){
                next.Text="Actualizar";
                Note("Feche o APKit antes de continuar. As definições e os atalhos serão mantidos.\r\n\r\n"+existing);
                Place(page,new Label(),"Será guardada uma cópia da instalação anterior junto da pasta do APKit.",0,110,430,76);
                return;
            }
        }
        if(n==0) {
            Note("Teste aplicações Android no seu PC com um dispositivo autorizado.\r\n\r\nO assistente verifica o pacote incluído antes de instalar para o seu utilizador.");
            Place(page,new Label(),"Instalação offline. Reserve 250 MB de espaço livre.",0,112,430,70);
        }else if(n==1) {
            Place(page,new Label(),"Pasta nova para o APKit",0,0,410,28);
            Place(page,folder,folder.Text,0,36,312,33);
            Place(page,new Button(),"Procurar…",319,32,112,36).Click+=(s,e)=>{
                using(var dialog=new FolderBrowserDialog()){
                    dialog.Description="Escolha a pasta onde será criada a subpasta APKit";
                    if(dialog.ShowDialog()==DialogResult.OK)folder.Text=Path.Combine(dialog.SelectedPath,"APKit");
                }
            };
            Place(page,shortcut,"Criar atalho no ambiente de trabalho",0,83,420,32);
            Place(page,new Label(),"Será criado um atalho no menu Iniciar.",0,129,425,45);
        }else if(n==2) {
            Note("APKit, ADB, scrcpy e licenças\r\n"+folder.Text);
            Place(page,new Label(),"Atalhos   /   Iniciar"+(shortcut.Checked?" e ambiente de trabalho":"")+"\r\nO ZIP verificado é mantido para a desinstalação.",0,108,430,80);
        }else if(n==3) {
            Note("A verificar e extrair os componentes. Aguarde.");
            Place(page,new ProgressBar(),"",0,105,432,14).Style=ProgressBarStyle.Marquee;
        }else {
            Note(backup==null?"Encontra o APKit no menu Iniciar.":"Cópia da versão anterior em "+backup);
            Place(page,launch,"Abrir o APKit agora",0,97,425,32);
            Place(page,updates,"Verificar actualizações ao abrir (GitHub)",0,137,430,36);
            updates.Checked=true;
            launch.CheckedChanged+=(a,b)=>updates.Enabled=launch.Checked;
            if(existing!=null)updates.Text="Activar verificações ao abrir (GitHub)";
        }
    }
    async void Advance(){
        if(busy)return;
        try {
            if(step==4){
                if(launch.Checked)Process.Start(new ProcessStartInfo(App(folder.Text),updates.Checked?"--enable-update-checks":"--disable-update-checks"){WorkingDirectory=folder.Text});
                Close();return;
            }
            if(step==1){
                if(!Path.IsPathRooted(folder.Text) || Path.GetPathRoot(folder.Text).Length!=3)throw new IOException("Escolha uma pasta local.");
                folder.Text=Path.GetFullPath(folder.Text).TrimEnd('\\');
                if(Directory.Exists(folder.Text)||File.Exists(folder.Text))throw new IOException("Escolha uma pasta que ainda não exista.");
            }
            if(step!=2){ShowStep(step+1);return;}
            var dir=folder.Text;
            busy=true;
            ShowStep(3);
            if(existing!=null){
                if(!Same(dir,Installed()) || previous!=Previous())throw new IOException("A instalação mudou. Reabra o instalador.");
                backup=await Task.Run(()=>Payload.Upgrade(dir, previous,
                    dest=>File.Copy(Self,Uninstaller(dest),false),
                    ()=>{using(var k=Registry.CurrentUser.OpenSubKey(Key,true)){
                        if(k==null || !Same(dir,k.GetValue("InstallLocation") as string) || previous!=(k.GetValue("DisplayVersion") as string))
                            throw new IOException("A instalação mudou.");
                        k.SetValue("DisplayVersion","0.2.11");
                    }}));
                ShowStep(4);
                return;
            }
            int result=await Task.Run(()=>Payload.Run(new[]{"install",dir,Here}));
            if(result!=0)throw new IOException(result==3?"O ZIP não corresponde à versão oficial 0.2.11.":"Verifique a pasta de destino, as permissões e o espaço livre.");
            Register(dir,shortcut.Checked);
            ShowStep(4);
        }catch(Exception e){MessageBox.Show(e.Message,"APKit");if(step==3)ShowStep(existing==null?1:2);}
        finally{busy=false;}
    }
}