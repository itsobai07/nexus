# Local transport fixture only. Never installs the service or requests elevation.
$ErrorActionPreference='Stop'
$compiler=Join-Path ([Environment]::GetFolderPath('Windows')) 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$test=Join-Path (Split-Path -Parent $PSScriptRoot) 'tests\ReportProbe.cs'
$source=Join-Path $PSScriptRoot 'Diagnostics.cs'
$temp=New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N')))
$out=Join-Path $temp.FullName 'Probe.exe'
try {
    & $compiler /nologo /target:exe /main:Probe /define:TEST_PIPE /r:System.Management.dll /r:System.ServiceProcess.dll /r:System.Web.Extensions.dll "/out:$out" $source $test
    if ($LASTEXITCODE -ne 0) {throw 'Channel test could not compile.'}
    & $out
    if ($LASTEXITCODE -ne 0) {throw 'Protected channel unavailable. Leave the service uninstalled.'}
} finally {
    if (Test-Path -LiteralPath $out) {Remove-Item -LiteralPath $out}
    [IO.Directory]::Delete($temp.FullName,$false)
}
