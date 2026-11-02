#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON_BIN="${PYTHON_BIN:-python3}"

PROFILES_CSV="A"
ENGINES_CSV="mongodb,postgresql"
QUERIES_CSV="Q1,Q2"
CONCURRENCY_CSV="1,10,50"
REPETITIONS_CSV="1,2,3"

MODE=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --profiles) PROFILES_CSV="$2"; shift 2 ;;
        --engines) ENGINES_CSV="$2"; shift 2 ;;
        --queries) QUERIES_CSV="$2"; shift 2 ;;
        --concurrency) CONCURRENCY_CSV="$2"; shift 2 ;;
        --repetitions) REPETITIONS_CSV="$2"; shift 2 ;;
        --smoke) MODE="smoke"; shift ;;
        --confirm-official) MODE="official"; shift ;;
        -h|--help)
            echo "Uso: run_benchmarks.sh [opciones]"
            echo "  --profiles A,B,C"
            echo "  --engines mongodb,postgresql"
            echo "  --queries Q1,Q2"
            echo "  --concurrency 1,10,50"
            echo "  --repetitions 1,2,3"
            echo "  --smoke | --confirm-official"
            exit 0
            ;;
        *)
            echo "Argumento desconocido: $1" >&2
            exit 2
            ;;
    esac
done

if [[ -z "$MODE" ]]; then
    echo "Debe especificar --smoke o --confirm-official." >&2
    exit 2
fi

if [[ ! -f "$ROOT/scripts/benchmark_runner_formal.py" ]]; then
    echo "No existe benchmark_runner_formal.py." >&2
    exit 1
fi

if [[ ! -f "$ROOT/docker-compose.yml" || ! -f "$ROOT/.env" ]]; then
    echo "Falta docker-compose.yml o .env en la raíz." >&2
    exit 1
fi

command -v docker >/dev/null 2>&1 || {
    echo "No se encontró Docker." >&2
    exit 1
}

command -v "$PYTHON_BIN" >/dev/null 2>&1 || {
    echo "No se encontró Python: $PYTHON_BIN" >&2
    exit 1
}

IFS=',' read -r -a PROFILES <<< "$PROFILES_CSV"
IFS=',' read -r -a ENGINES <<< "$ENGINES_CSV"
IFS=',' read -r -a QUERIES <<< "$QUERIES_CSV"
IFS=',' read -r -a CONCURRENCIES <<< "$CONCURRENCY_CSV"
IFS=',' read -r -a REPETITIONS <<< "$REPETITIONS_CSV"

validate_values() {
    local value
    local allowed="$1"
    shift

    for value in "$@"; do
        case ",$allowed," in
            *,"$value",*) ;;
            *)
                echo "Valor no permitido: $value" >&2
                exit 2
                ;;
        esac
    done
}

validate_values "A,B,C" "${PROFILES[@]}"
validate_values "mongodb,postgresql" "${ENGINES[@]}"
validate_values "Q1,Q2" "${QUERIES[@]}"
validate_values "1,10,50" "${CONCURRENCIES[@]}"

for value in "${REPETITIONS[@]}"; do
    [[ "$value" =~ ^[1-9][0-9]*$ ]] || {
        echo "Repetición inválida: $value" >&2
        exit 2
    }
done

if [[ "$MODE" == "smoke" && ${#PROFILES[@]} -ne 1 ]]; then
    echo "Smoke debe utilizar exactamente un perfil." >&2
    exit 2
fi

TOTAL=$((
    ${#PROFILES[@]} *
    ${#ENGINES[@]} *
    ${#QUERIES[@]} *
    ${#CONCURRENCIES[@]} *
    ${#REPETITIONS[@]}
))

echo "========== MATRIZ DEL BENCHMARK =========="
echo "Perfiles: ${PROFILES[*]}"
echo "Motores: ${ENGINES[*]}"
echo "Consultas: ${QUERIES[*]}"
echo "Concurrencias: ${CONCURRENCIES[*]}"
echo "Repeticiones: ${REPETITIONS[*]}"
echo "Modo: $MODE"
echo "Total de ejecuciones: $TOTAL"

if [[ "$MODE" == "official" ]]; then
    echo
    echo "ATENCIÓN: se ejecutarán mediciones oficiales."
    read -r -p "Escriba EJECUTAR para continuar: " confirmation

    if [[ "$confirmation" != "EJECUTAR" ]]; then
        echo "Campaña cancelada."
        exit 1
    fi
fi

apply_profile() {
    local profile="$1"
    local engine="$2"
    local profile_file="$ROOT/config/profiles/profile-${profile,,}.json"

    [[ -f "$profile_file" ]] || {
        echo "No existe el perfil: $profile_file" >&2
        return 1
    }

    echo "Aplicando perfil $profile para $engine..."

    "$PYTHON_BIN" - "$profile_file" "$ROOT/.env" <<'PY'
import json
import re
import sys
from pathlib import Path

profile_path = Path(sys.argv[1])
env_path = Path(sys.argv[2])

with profile_path.open(encoding="utf-8") as f:
    profile = json.load(f)

cpus = profile.get("cpus")
memory = profile.get("memory")
memory_swap = profile.get("memory_swap")

if not isinstance(cpus, (int, float)) or cpus <= 0:
    raise SystemExit("Valor cpus inválido en el perfil.")

for key, value in (("memory", memory), ("memory_swap", memory_swap)):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]*[mMgG]", value):
        raise SystemExit(f"Valor {key} inválido en el perfil.")

updates = {
    "CPU_LIMIT": str(cpus),
    "MEMORY_LIMIT": memory,
    "MEMORY_SWAP_LIMIT": memory_swap,
}

lines = env_path.read_text(encoding="utf-8").splitlines(keepends=True)

for key, value in updates.items():
    matches = [
        i for i, line in enumerate(lines)
        if re.match(r"^\s*" + re.escape(key) + r"\s*=", line)
    ]

    if len(matches) != 1:
        raise SystemExit(
            f"{key}: se esperaba exactamente una definición en .env; "
            f"encontradas: {len(matches)}"
        )

    index = matches[0]
    ending = "\r\n" if lines[index].endswith("\r\n") else (
        "\n" if lines[index].endswith("\n") else ""
    )
    lines[index] = f"{key}={value}{ending}"

env_path.write_text("".join(lines), encoding="utf-8")
print("Variables de recursos actualizadas.")
PY

    docker compose --profile mongodb --profile postgresql stop
    docker compose --profile "$engine" up -d --force-recreate "$engine"
    docker compose --profile "$engine" ps
}

COMPLETED=0
FAILED=0

for profile in "${PROFILES[@]}"; do
    for engine in "${ENGINES[@]}"; do

        echo
        echo "========== PERFIL $profile / $engine =========="

        apply_profile "$profile" "$engine"

        for query in "${QUERIES[@]}"; do
            for concurrency in "${CONCURRENCIES[@]}"; do
                for repetition in "${REPETITIONS[@]}"; do

                    COMPLETED=$((COMPLETED + 1))

                    echo
                    echo "[$COMPLETED/$TOTAL] $engine $query $profile c$concurrency r$repetition"

                    if [[ "$MODE" == "smoke" ]]; then
                        if "$PYTHON_BIN" scripts/benchmark_runner_formal.py \
                            --engine "$engine" \
                            --query "$query" \
                            --profile "$profile" \
                            --concurrency "$concurrency" \
                            --repetition "$repetition" \
                            --smoke; then
                            :
                        else
                            status=$?
                            FAILED=$((FAILED + 1))
                            echo "Falló la ejecución (código $status). Campaña detenida." >&2
                            echo "Fallos registrados: $FAILED" >&2
                            exit "$status"
                        fi
                    else
                        if "$PYTHON_BIN" scripts/benchmark_runner_formal.py \
                            --engine "$engine" \
                            --query "$query" \
                            --profile "$profile" \
                            --concurrency "$concurrency" \
                            --repetition "$repetition" \
                            --confirm-official; then
                            :
                        else
                            status=$?
                            FAILED=$((FAILED + 1))
                            echo "Falló la ejecución (código $status). Campaña detenida." >&2
                            echo "Fallos registrados: $FAILED" >&2
                            exit "$status"
                        fi
                    fi
                done
            done
        done
    done
done

echo
echo "========== RESUMEN =========="
echo "Ejecuciones procesadas: $COMPLETED"
echo "Fallos: $FAILED"