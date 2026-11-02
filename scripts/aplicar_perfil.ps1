param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("A", "B", "C")]
    [string]$Perfil,

    [Parameter(Mandatory = $true)]
    [ValidateSet("mongodb", "postgresql")]
    [string]$Motor
)

$ErrorActionPreference = "Stop"

$raiz = Split-Path -Parent $PSScriptRoot
$archivoPerfil = Join-Path $raiz "config\profiles\profile-$($Perfil.ToLower()).json"
$archivoEnv = Join-Path $raiz ".env"

if (-not (Test-Path $archivoPerfil)) {
    throw "No existe el archivo del perfil: $archivoPerfil"
}

if (-not (Test-Path $archivoEnv)) {
    throw "No se encontró el archivo .env."
}

$perfilConfig = Get-Content $archivoPerfil -Raw | ConvertFrom-Json

if ($perfilConfig.cpus -le 0 -or
    $perfilConfig.memory -notmatch '^\d+m$' -or
    $perfilConfig.memory_swap -notmatch '^\d+m$') {
    throw "La configuración del perfil no es válida."
}

$lineas = [System.Collections.Generic.List[string]]::new()
(Get-Content $archivoEnv) | ForEach-Object {
    $lineas.Add($_)
}

$valores = @{
    CPU_LIMIT = [string]$perfilConfig.cpus
    MEMORY_LIMIT = [string]$perfilConfig.memory
    MEMORY_SWAP_LIMIT = [string]$perfilConfig.memory_swap
}

foreach ($clave in $valores.Keys) {
    $coincidencias = @(
        for ($i = 0; $i -lt $lineas.Count; $i++) {
            if ($lineas[$i] -match "^$clave=") {
                $i
            }
        }
    )

    if ($coincidencias.Count -ne 1) {
        throw "Se esperaba exactamente una definición de $clave en .env."
    }

    $lineas[$coincidencias[0]] = "$clave=$($valores[$clave])"
}

$utf8SinBOM = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines($archivoEnv, $lineas, $utf8SinBOM)

Write-Host "Perfil configurado: $($perfilConfig.name)"
Write-Host "Motor seleccionado: $Motor"
Write-Host "CPU: $($perfilConfig.cpus)"
Write-Host "RAM: $($perfilConfig.memory)"
Write-Host "Memoria + swap: $($perfilConfig.memory_swap)"

Push-Location $raiz

try {
    docker compose --profile mongodb --profile postgresql stop

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudieron detener los servicios del benchmark."
    }

    docker compose --profile $Motor up -d --force-recreate $Motor

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo recrear el servicio $Motor."
    }

    Write-Host "`nContenedores:"
    docker compose --profile $Motor ps

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo consultar el estado del contenedor."
    }
}
finally {
    Pop-Location
}
