param(
    [ValidateSet("A", "B", "C")]
    [string[]]$Profiles = @("A", "B", "C"),
    [switch]$DryRun,
    [switch]$NoResume
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$campaign = Join-Path $PSScriptRoot "run_campaign_refined.py"
$arguments = @($campaign, "--profiles") + $Profiles
if ($DryRun) { $arguments += "--dry-run" }
if ($NoResume) { $arguments += "--no-resume" }
Push-Location $root
try {
    & python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "La campaña refinada terminó con código $LASTEXITCODE. Revisa results/raw/formal_refined/campaign_log.csv."
    }
}
finally { Pop-Location }
