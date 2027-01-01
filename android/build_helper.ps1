param([string]$Output=(Join-Path $PSScriptRoot 'out'))
$ErrorActionPreference='Stop'
$cs=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$icon=Join-Path (Split-Path $PSScriptRoot -Parent) 'ui\app.ico'
$name=([char[]](0x624B,0x673A,0x540C,0x6B65,0x52A9,0x624B) -join '')+'.exe'
if(!(Test-Path -LiteralPath $Output)) { [void][IO.Directory]::CreateDirectory($Output) }
$exe=Join-Path $Output $name
& $cs /nologo /target:winexe /optimize+ /platform:anycpu /codepage:65001 "/win32icon:$icon" "/out:$exe" /r:System.Windows.Forms.dll "$PSScriptRoot\desktop\PhoneLink.cs"
if($LASTEXITCODE -ne 0){throw 'Companion build failed'}
Write-Output $exe
