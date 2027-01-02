param([string]$Archive="$PSScriptRoot\..\APKit-windows-x64.zip")
$ErrorActionPreference = 'Stop'
$pkg = (Resolve-Path -LiteralPath $Archive).Path
Push-Location $PSScriptRoot
try {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip=[IO.Compression.ZipFile]::OpenRead($pkg)
    try {
        $ico=$zip.GetEntry('APKit.ico')
        if(!$ico -or !$zip.GetEntry('APKit.exe')){throw 'Invalid package'}
        [IO.Compression.ZipFileExtensions]::ExtractToFile($ico,"$pwd\logo.ico",$true)
    } finally {$zip.Dispose()}
    $digest=(Get-FileHash -LiteralPath $pkg -Algorithm SHA256).Hash.ToLowerInvariant()
    $payload=(Get-Content Payload.cs -Raw -Encoding UTF8).Replace('PACKAGE_SHA256',$digest)
    $source=Join-Path $pwd ('Payload.'+[guid]::NewGuid().ToString('N')+'.cs')
    [IO.File]::WriteAllText($source,$payload)
    try {
        & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /codepage:65001 /out:APKit-0.2.10-Setup-x64.exe "/resource:$pkg,APKit.zip" /win32manifest:Setup.manifest /win32icon:logo.ico /r:Microsoft.CSharp.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll $source Setup.cs Cover.cs
        if($LASTEXITCODE){throw 'C#'}
    } finally {Remove-Item -LiteralPath $source}
    Get-FileHash .\APKit-0.2.10-Setup-x64.exe
} finally {Pop-Location}
