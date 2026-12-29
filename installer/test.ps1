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
$src=$source.Replace('internal static int Run','static int Main')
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