param(
    [string]$Sdk = $env:ANDROID_HOME,
    [string]$JavaHome = $env:JAVA_HOME,
    [string]$Output = (Join-Path $PSScriptRoot 'out'),
    [string]$KeyHome = (Join-Path $env:LOCALAPPDATA 'StickerBox\MobileSigning')
)
$ErrorActionPreference = 'Stop'
$utf8 = [Text.UTF8Encoding]::new($false)
if (!$JavaHome -and (Test-Path -LiteralPath 'C:\Program Files\Java\jdk-17')) { $JavaHome='C:\Program Files\Java\jdk-17' }
if (!$Sdk -or !$JavaHome) { throw 'Set ANDROID_HOME and JAVA_HOME first.' }
$env:JAVA_HOME = $JavaHome
$env:PATH = "$JavaHome\bin;" + $env:PATH
$bt=Join-Path $Sdk 'build-tools\36.0.0'
$rt=Join-Path $Sdk 'platforms\android-36\android.jar'
$lib=Join-Path $bt 'core-lambda-stubs.jar'
$java=Join-Path $JavaHome 'bin\java.exe'
foreach($item in @($rt,$java,"$bt\aapt2.exe","$bt\zipalign.exe","$bt\lib\d8.jar","$bt\lib\apksigner.jar")){
    if(!(Test-Path -LiteralPath $item)) {throw "Missing $item"}
}
function Invoke-BuildTool {
    param($Tool)
    & $Tool @args
    if ($LASTEXITCODE -ne 0) {throw "Build step failed ($Tool, $LASTEXITCODE)"}
}
$Output=[IO.Path]::GetFullPath($Output)
$work=Join-Path $Output ('build-'+[guid]::NewGuid().ToString('N').Substring(0,8))
foreach ($folder in @($Output,$work,"$work\generated","$work\classes","$work\dex",$KeyHome)) {
    if (!(Test-Path -LiteralPath $folder)) { [void][IO.Directory]::CreateDirectory($folder) }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    Invoke-BuildTool "$bt\aapt2.exe" compile --dir res -o "$work\resources.zip"
    Invoke-BuildTool "$bt\aapt2.exe" link -I $rt --java "$work\generated" --manifest AndroidManifest.xml --min-sdk-version 28 --target-sdk-version 36 -o "$work\base.apk" "$work\resources.zip"
} finally { Pop-Location }
$files=Get-ChildItem -LiteralPath "$PSScriptRoot\src","$work\generated" -File -Filter '*.java' -Recurse | Sort-Object FullName | ForEach-Object { '"'+$_.FullName.Replace('\','/')+'"' }
[IO.File]::WriteAllLines("$work\sources.txt",[string[]]$files,$utf8)
Invoke-BuildTool "$JavaHome\bin\javac.exe" '-J-Dfile.encoding=UTF-8' '-J-Xmx384m' -encoding UTF-8 -source 8 -target 8 '-g:source,lines' -bootclasspath "$rt;$lib" -d "$work\classes" "@$work\sources.txt"
Invoke-BuildTool "$JavaHome\bin\jar.exe" cf "$work\code.jar" -C "$work\classes" .
Invoke-BuildTool $java '-Xmx448m' -cp "$bt\lib\d8.jar" com.android.tools.r8.D8 --release --min-api 28 --lib $rt --output "$work\dex" "$work\code.jar"
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [IO.Compression.ZipFile]::Open("$work\base.apk",[IO.Compression.ZipArchiveMode]::Update)
try {
    foreach($item in Get-ChildItem -LiteralPath "$work\dex" -Filter '*.dex') {
        [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,$item.FullName,$item.Name,[IO.Compression.CompressionLevel]::Optimal)
    }
} finally { $zip.Dispose() }
Invoke-BuildTool "$bt\zipalign.exe" -f -p 4 "$work\base.apk" "$work\aligned.apk"
$keyFile=Join-Path $KeyHome 'mobile.p12'
$secretFile=Join-Path $KeyHome 'pass.dpapi'
if((Test-Path -LiteralPath $keyFile) -ne (Test-Path -LiteralPath $secretFile)) {
    throw 'Incomplete local signing key. Restore the original signing material to keep upgrades compatible.'
}
try {
    if (!(Test-Path -LiteralPath $keyFile)) {
        $random=[Security.Cryptography.RandomNumberGenerator]::Create()
        $bytes=New-Object byte[] 32
        $random.GetBytes($bytes)
        $random.Dispose()
        $env:BOX_APK_PASSWORD=[Convert]::ToBase64String($bytes)
        $encrypted=ConvertFrom-SecureString (ConvertTo-SecureString $env:BOX_APK_PASSWORD -AsPlainText -Force)
        Invoke-BuildTool "$JavaHome\bin\keytool.exe" -genkeypair -keystore $keyFile -storetype PKCS12 -alias stickerbox '-storepass:env' BOX_APK_PASSWORD '-keypass:env' BOX_APK_PASSWORD -keyalg RSA -keysize 3072 -validity 12000 -dname 'CN=StickerBox Mobile,O=Local' -noprompt
        [IO.File]::WriteAllText($secretFile,$encrypted,$utf8)
    } else {
        $secure=ConvertTo-SecureString ([IO.File]::ReadAllText($secretFile))
        $env:BOX_APK_PASSWORD=[Net.NetworkCredential]::new('', $secure).Password
    }
    Invoke-BuildTool $java -jar "$bt\lib\apksigner.jar" sign --ks $keyFile --ks-key-alias stickerbox --ks-pass env:BOX_APK_PASSWORD --key-pass env:BOX_APK_PASSWORD --v4-signing-enabled false --out "$work\signed.apk" "$work\aligned.apk"
} finally { $env:BOX_APK_PASSWORD=$null }
Invoke-BuildTool $java -jar "$bt\lib\apksigner.jar" verify --verbose --print-certs "$work\signed.apk"
Invoke-BuildTool "$bt\zipalign.exe" -c -p 4 "$work\signed.apk"
Copy-Item -LiteralPath "$work\signed.apk" -Destination "$Output\StickerBox.apk"
Write-Output "Signed build ready at $Output\StickerBox.apk"
