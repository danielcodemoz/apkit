$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    Add-Type -AssemblyName System.Drawing
    $b=[Drawing.Bitmap]::new(164,314,[Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $g=[Drawing.Graphics]::FromImage($b)
    $g.SmoothingMode='AntiAlias'
    $g.Clear([Drawing.ColorTranslator]::FromHtml('#064941'))
    $pen=[Drawing.Pen]::new([Drawing.ColorTranslator]::FromHtml('#16685f'),1)
    for($i=0;$i -lt 14;$i++){$g.DrawEllipse($pen,-114,178+$i*7,278,170)}
    $ico=[Drawing.Bitmap]::new(64,64)
    $ig=[Drawing.Graphics]::FromImage($ico)
    $ig.SmoothingMode='AntiAlias'
    $ig.Clear([Drawing.ColorTranslator]::FromHtml('#064941'))
    function Add-ParcelSurface($colour,[Drawing.Point[]]$points) {
        $brush=[Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($colour))
        $ig.FillPolygon($brush,$points)
        $brush.Dispose()
    }
    Add-ParcelSurface '#ffdb44' @('4,18','32,4','60,18','32,32')
    Add-ParcelSurface '#ffb714' @('4,18','32,32','32,60','4,46')
    Add-ParcelSurface '#df8100' @('32,32','60,18','60,46','32,60')
    $g.DrawImage($ico,19,28,64,64)
    $g.DrawString('APKit',[Drawing.Font]::new('Segoe UI',23,[Drawing.FontStyle]::Bold),[Drawing.Brushes]::White,18,95)
    $g.DrawString('WINDOWS   /   x64',[Drawing.Font]::new('Segoe UI',9),[Drawing.Brushes]::Gold,22,145)
    $g.DrawString('DanielPro',[Drawing.Font]::new('Segoe UI',10),[Drawing.Brushes]::White,22,277)
    $b.Save("$pwd\apkit.bmp",[Drawing.Imaging.ImageFormat]::Bmp)
    $stream=[IO.File]::Create("$pwd\logo.ico")
    [Drawing.Icon]::FromHandle($ico.GetHicon()).Save($stream)
    $stream.Dispose()
    $ig.Dispose();$ico.Dispose();$g.Dispose();$b.Dispose()
    & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /codepage:65001 /out:APKit-0.2.6-Setup-x64.exe /resource:apkit.bmp /win32icon:logo.ico /r:Microsoft.CSharp.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll Payload.cs Setup.cs
    if($LASTEXITCODE){throw 'C#'}
    Get-FileHash .\APKit-0.2.6-Setup-x64.exe
} finally {Pop-Location}