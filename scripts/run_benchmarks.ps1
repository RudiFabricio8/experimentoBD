param(
    [ValidateSet("A", "B", "C")]
    [string[]]$Profiles = @("A"),

    [ValidateSet("mongodb", "postgresql")]
    [string[]]$Engines = @("mongodb", "postgresql"),

    [ValidateSet("Q1", "Q2")]
    [string[]]$Queries = @("Q1", "Q2"),

    [ValidateSet(1, 10, 50)]
    [int[]]$Concurrency = @(1, 10, 50),

    [int[]]$Repetitions = @(1, 2, 3),

    [switch]$Smoke,

    [switch]$ConfirmOfficial
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$runner = Join-Path $PSScriptRoot "benchmark_runner_formal.py"
$profileScript = Join-Path $PSScriptRoot "aplicar_perfil.ps1"

if (-not (Test-Path $runner)) {
    throw "No existe el ejecutor formal."
}

if (-not (Test-Path $profileScript)) {
    throw "No existe aplicar_perfil.ps1."
}

if ($Smoke -and $ConfirmOfficial) {
    throw "No se pueden combinar Smoke y ConfirmOfficial."
}

if (-not $Smoke -and -not $ConfirmOfficial) {
    throw "Debe especificar -Smoke o -ConfirmOfficial."
}

if ($Smoke -and $Profiles.Count -ne 1) {
    throw "La prueba smoke debe utilizar un solo perfil."
}

$modeArgs = if ($Smoke) {
    @("--smoke")
}
else {
    @("--confirm-official")
}

$total = $Profiles.Count * $Engines.Count *
         $Queries.Count * $Concurrency.Count *
         $Repetitions.Count

Write-Host "`n========== MATRIZ DEL BENCHMARK =========="
Write-Host "Perfiles: $($Profiles -join ', ')"
Write-Host "Motores: $($Engines -join ', ')"
Write-Host "Consultas: $($Queries -join ', ')"
Write-Host "Concurrencias: $($Concurrency -join ', ')"
Write-Host "Repeticiones: $($Repetitions -join ', ')"
Write-Host "Modo: $(if ($Smoke) {'SMOKE'} else {'OFFICIAL'})"
Write-Host "Total de ejecuciones: $total"

if (-not $Smoke) {
    Write-Host "`nATENCIÓN: se ejecutarán mediciones oficiales."
    $confirmation = Read-Host "Escriba EJECUTAR para continuar"

    if ($confirmation -cne "EJECUTAR") {
        throw "Campaña cancelada por el usuario."
    }
}

$completed = 0
$failed = 0

Push-Location $root

try {
    foreach ($profile in $Profiles) {
        foreach ($engine in $Engines) {

            Write-Host "`n========== PERFIL $profile / $engine =========="

            & $profileScript -Perfil $profile -Motor $engine

            if ($LASTEXITCODE -ne 0) {
                throw "Falló la aplicación del perfil $profile para $engine."
            }

            foreach ($query in $Queries) {
                foreach ($concurrency in $Concurrency) {
                    foreach ($repetition in $Repetitions) {

                        $completed++
                        Write-Host "`n[$completed/$total] $engine $query $profile c$concurrency r$repetition"

                        $arguments = @(
                            $runner,
                            "--engine", $engine,
                            "--query", $query,
                            "--profile", $profile,
                            "--concurrency", "$concurrency",
                            "--repetition", "$repetition"
                        ) + $modeArgs

                        & python @arguments

                        if ($LASTEXITCODE -ne 0) {
                            $failed++
                            throw "Falló la ejecución $engine $query $profile c$concurrency r$repetition. Campaña detenida."
                        }
                    }
                }
            }
        }
    }
}
finally {
    Pop-Location
}

Write-Host "`n========== RESUMEN =========="
Write-Host "Ejecuciones procesadas: $completed"
Write-Host "Fallos: $failed"
