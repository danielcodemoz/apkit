$ErrorActionPreference='Stop'
$source = Get-Content -LiteralPath "$PSScriptRoot\Payload.cs" -Raw
$dir=Join-Path $PSScriptRoot ('test-'+[guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($dir)
Add-Type -AssemblyName System.IO.Compression.FileSystem
$pkg=Join-Path $dir 'APKit-windows-x64.zip'
$zip=[IO.Compression.ZipFile]::Open($pkg,'Create')
foreach($name in @('APKit.exe','APKit.ico','scrcpy/adb.exe','scrcpy/scrcpy.exe','scrcpy/scrcpy-server','scrcpy/LICENSE.txt','NOTICE','THIRD-PARTY-NOTICES.md','LICENSES/scrcpy-LICENSE-Apache-2.0.txt')){
    $writer=[IO.StreamWriter]::new($zip.CreateEntry($name).Open())
    $writer.Write('demo')
    $writer.Dispose()
}
$zip.Dispose()
$src=$source.Replace('internal static int Run','static int Main(string[] argv){return Run(argv);} internal static int Run')
$dest=Join-Path $dir 'App'
function Test-Package([string]$code,[int]$expected,[string]$mode) {
    $probe=Join-Path $dir 'probe.exe'
    [IO.File]::WriteAllText("$dir\probe.cs",$code)
    & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /platform:x64 /out:$probe "/resource:$pkg,APKit.zip" /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll "$dir\probe.cs"
    if($LASTEXITCODE){throw 'Compile'}
    & $probe $mode $dest $dir
    if($LASTEXITCODE -ne $expected){throw "Expected $expected got $LASTEXITCODE"}
}
Test-Package $src 3 install
if(Test-Path $dest){throw 'Accepted unknown package'}
$demo=$src -replace 'PACKAGE_SHA256',(Get-FileHash $pkg).Hash.ToLowerInvariant()
Test-Package $demo 0 install
if(!(Test-Path "$dest\scrcpy\adb.exe")){throw 'Missing file'}
Test-Package $demo 2 install
[IO.File]::WriteAllText("$dest\NOTICE",'updated')
[IO.File]::WriteAllText("$dest\user.txt",'personal')
Test-Package $demo 0 remove
if((Test-Path "$dest\APKit.exe") -or !(Test-Path "$dest\NOTICE") -or !(Test-Path "$dest\user.txt")){throw 'Removal'}
Write-Output 'PASS checksum, extraction, no overwrite, preserve additions and modified files'

# Simulate a registered 0.2.10 tree, including a user file, without touching HKCU.
$exercise=@'
    static int Main(string[] args) {
        var root=args[0];
        var main=Path.Combine(root,"APKit.exe");
        var note=Path.Combine(root,"user.txt");
        Directory.CreateDirectory(root);
        File.WriteAllText(main,"old");
        File.WriteAllText(note,"personal");
        File.WriteAllText(Path.Combine(root,"APKit-Remover.exe"),"uninstaller");
        File.WriteAllText(Path.Combine(root,"APKit-0.2.10.zip"),"previous");
        try { Upgrade(root,"0.2.11",d=>{},()=>{}); return 1; } catch(IOException) {}
        try { Upgrade(root,"0.2.10",d=>{},()=>{throw new IOException("registry");}); return 2; } catch(IOException) {}
        if(File.ReadAllText(main)!="old" || File.ReadAllText(note)!="personal")return 3;
        using(File.Open(main,FileMode.Open,FileAccess.Read,FileShare.None)){
            try{Upgrade(root,"0.2.10",d=>{},()=>{});return 4;}catch(IOException){}
        }
        string backup=Upgrade(root,"0.2.10",d=>File.WriteAllText(Path.Combine(d,"APKit-Remover.exe"),"new"),()=>{});
        if(File.ReadAllText(main)!="demo" || File.ReadAllText(Path.Combine(backup,"user.txt"))!="personal" ||
            File.ReadAllText(Path.Combine(backup,"APKit.exe"))!="old")return 5;
        return 0;
    }
'@
$probe=Join-Path $dir 'upgrade.exe'
$src2=$source.Replace('PACKAGE_SHA256',(Get-FileHash $pkg).Hash.ToLowerInvariant()).Replace('internal static int Run',$exercise+[Environment]::NewLine+'internal static int Run')
[IO.File]::WriteAllText("$dir\upgrade.cs",$src2)
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /platform:x64 /out:$probe "/resource:$pkg,APKit.zip" /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll "$dir\upgrade.cs"
if($LASTEXITCODE){throw 'Compile upgrade'}
& $probe "$dir\APKit old"
if($LASTEXITCODE){throw "Upgrade failed $LASTEXITCODE"}
Write-Output 'PASS upgrade 0.2.10, lock, rollback, previous copy and downgrade rejection'
