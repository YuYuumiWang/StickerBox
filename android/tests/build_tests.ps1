param(
    [string]$Sdk=$env:ANDROID_HOME,
    [string]$JavaHome=$env:JAVA_HOME,
    [string]$Output=(Join-Path $PSScriptRoot '..\out\tests'),
    [string]$Python
)
$ErrorActionPreference='Stop'
$src=Split-Path $PSScriptRoot -Parent
$root=Split-Path $src -Parent
if(!$Python) {
    $Python=Join-Path $root 'runtime\python.exe'
    if(!(Test-Path -LiteralPath $Python)) { $Python=Join-Path $root '.venv\Scripts\python.exe' }
}
if(!(Test-Path -LiteralPath $Python)) { throw 'Provide -Python with the Windows Python interpreter path.' }
$case=Join-Path ([IO.Path]::GetFullPath($Output)) ('case-'+[Guid]::NewGuid().ToString('N').Substring(0,8))
$testSigning=Join-Path $Output 'test-signing'
$fixture=Join-Path $case 'fixtures'
[void][IO.Directory]::CreateDirectory($case)
& $Python -B -X utf8 "$PSScriptRoot\fixtures.py" $fixture 48
if($LASTEXITCODE -ne 0){throw 'fixture export failed'}
foreach($suite in @('core','receiver')){
    $folder=Join-Path $case $suite
    Copy-Item -LiteralPath "$PSScriptRoot\$suite" -Destination $folder -Recurse
    Copy-Item -LiteralPath "$src\build.ps1" -Destination "$folder\build.ps1"
    if($suite -eq 'core'){
        foreach($name in @('Box','Catalog','ExpiryJob','Transfer','Item','Media','OriginalProvider','Carry','Folders')){
            Copy-Item -LiteralPath "$src\src\cn\stickerbox\mobile\$name.java" -Destination "$folder\src\$name.java"
        }
        [void][IO.Directory]::CreateDirectory("$folder\res\raw")
        $inputs=@{'base'='base';'notes'='notes';'delta'='delta2'}
        foreach($name in $inputs.Keys){
            $file=Get-ChildItem -LiteralPath "$fixture\$($inputs[$name])" -Filter '*.zip' -File
            if(@($file).Count -ne 1){throw 'unexpected fixture'}
            Copy-Item -LiteralPath $file.FullName -Destination "$folder\res\raw\$name.zip"
        }
        Copy-Item -LiteralPath "$fixture\bad-body.zip" -Destination "$folder\res\raw\tampered.zip"
        Copy-Item -LiteralPath "$fixture\partial.zip" -Destination "$folder\res\raw\partial.zip"
    }
    & "$folder\build.ps1" -Sdk $Sdk -JavaHome $JavaHome -Output "$case\$suite-out" -KeyHome $testSigning
    if($LASTEXITCODE -ne 0){throw "test build failed $suite"}
}
Write-Output "Test projects and APKs (for disposable emulators only): $case"
