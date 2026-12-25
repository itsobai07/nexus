# Run explicitly from a 64-bit administrator PowerShell after reviewing Diagnostics.cs.
# No driver, scheduled task, firewall rule, or automatic startup.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet('Install','Remove')][string]$Action,
    [ValidatePattern('^S-1-5-21-[0-9]+-[0-9]+-[0-9]+-[0-9]+$')][string]$OperatorSid
)
$ErrorActionPreference='Stop'
$identity=[Security.Principal.WindowsIdentity]::GetCurrent()
$principal=[Security.Principal.WindowsPrincipal]::new($identity)
if (-not [Environment]::Is64BitProcess -or -not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Open a 64-bit administrator PowerShell window first.'
}
$serviceName='Nexus05Diagnostics'
$base=[Environment]::GetFolderPath('ProgramFiles')
$root=Join-Path $base $serviceName
$exe=Join-Path $root 'Diagnostics.exe'
$service=Get-Service -Name $serviceName -ErrorAction SilentlyContinue
if ($Action -eq 'Remove') {
    if (-not $service) { throw 'Service is not installed.' }
    $key=Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Services\Nexus05Diagnostics'
    if (-not $key.ImagePath.StartsWith(('"' + $exe + '" --service '),[StringComparison]::OrdinalIgnoreCase)) {throw 'Unexpected service image. Check Services.'}
    if ($service.Status -ne 'Stopped') {throw 'Wait until the current report finishes.'}
    if ((Get-Item -LiteralPath $root).Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Unexpected installation folder.'}
    & (Join-Path ([Environment]::SystemDirectory) 'sc.exe') delete $serviceName
    if ($LASTEXITCODE -ne 0) {throw 'Windows could not remove this service.'}
    Remove-Item -LiteralPath $exe
    if (-not (Get-ChildItem -LiteralPath $root -Force)) {[IO.Directory]::Delete($root,$false)}
    return
}
if ($service -or (Test-Path -LiteralPath $root)) {throw 'An installation already exists. Review it before proceeding.'}
if (-not $OperatorSid) {throw 'Pass -OperatorSid with the SID of the standard Windows account running NYX.'}
$sid=[Security.Principal.SecurityIdentifier]::new($OperatorSid)
$operator=$sid.Translate([Security.Principal.NTAccount])
Write-Output "Only the selected account will receive reports ($operator)."
$csc=Join-Path ([Environment]::GetFolderPath('Windows')) 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$source=Join-Path $PSScriptRoot 'Diagnostics.cs'
if (-not (Test-Path -LiteralPath $csc -PathType Leaf)) {throw 'Missing Windows .NET Framework compiler.'}
New-Item -ItemType Directory -Path $root | Out-Null
Push-Location -LiteralPath $root
try {
    & $csc /nologo /target:exe /r:System.Management.dll /r:System.ServiceProcess.dll /r:System.Web.Extensions.dll "/out:$exe" $source
    if ($LASTEXITCODE -ne 0) {throw 'Reader compilation failed.'}
    $binary='"' + $exe + '" --service ' + $sid.Value
    New-Service -Name $serviceName -BinaryPathName $binary -DisplayName 'NEXUS 05 Diagnostics' -StartupType Manual -Description 'Returns one selected read-only Windows report, then exits.' | Out-Null
    Write-Output 'Installed for manual start. No report was requested.'
} finally {Pop-Location}
