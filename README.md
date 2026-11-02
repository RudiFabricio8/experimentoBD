# Benchmark de bases de datos documentales: MongoDB vs PostgreSQL JSONB

Repositorio: https://github.com/RudiFabricio8/experimentoBD

## Descripción

Experimento comparativo de rendimiento entre MongoDB y PostgreSQL utilizando documentos JSON y consultas equivalentes. Se evalúan operaciones de agregación, filtrado, ordenamiento y límites de resultados bajo diferentes niveles de concurrencia y perfiles de recursos.

## Tecnologías

- MongoDB 8.0.34
- PostgreSQL 16.15 con JSONB
- Docker y Docker Compose
- Python 3.12 o superior
- Prometheus y cAdvisor para métricas de recursos

## Estructura del proyecto

| Directorio | Contenido |
|---|---|
| `config/` | Configuración del benchmark, perfiles y monitorización |
| `evidence/` | Evidencias de importación, validación, consultas y entorno |
| `queries/` | Consultas equivalentes para MongoDB y PostgreSQL |
| `report/` | Informe técnico, CSV compatible y gráficas |
| `results/raw/formal/` | Resultados oficiales, latencias y métricas |
| `results/raw/` | Dataset y resultados auxiliares |
| `scripts/` | Generación de datos, importación, ejecución y análisis |

## Dataset

El dataset principal contiene 500,000 órdenes y aproximadamente 1.5 millones de elementos.

- Semilla: `20261031`
- Archivo: `results/raw/orders.jsonl`
- SHA-256: `b747bdfea2eb07770c91277133cd9536b6b7bc2a0b044bb1f55da20d44476c9b`

El archivo JSONL original no se incluye en Git por su tamaño. Puede generarse mediante `scripts/synthetic_data_generator.py`. El manifiesto y las evidencias de verificación se conservan en `evidence/dataset/`.

## Consultas evaluadas

- **Q1:** agregación de elementos de órdenes, filtrado por precio y agrupación de resultados.
- **Q2:** filtrado por estado de pago y fecha, ordenamiento por importe y límite de resultados.

Las consultas se encuentran en `queries/mongodb/` y `queries/postgresql/`.

## Matriz experimental

La matriz de diseño contempla:

- 3 perfiles de recursos: A, B y C.
- 2 motores: MongoDB y PostgreSQL.
- 2 consultas: Q1 y Q2.
- 3 niveles de concurrencia: 1, 10 y 50.
- 3 repeticiones por combinación.

Total previsto: **108 ejecuciones**, equivalentes a 54 por consulta.

### Estado de la campaña documentada

La campaña oficial disponible corresponde al perfil A:

- 33 ejecuciones válidas de 36 previstas.
- Tres ejecuciones de la condición PostgreSQL Q1 con concurrencia 50 quedaron sin completar.
- Se realizaron dos intentos fallidos para esa condición; no se ha confirmado una causa raíz.
- Los perfiles B y C no cuentan todavía con una campaña oficial completa.

Los resultados incompletos no se presentan como mediciones válidas ni se sustituyen por valores inventados. El informe técnico detalla las limitaciones.

## Resultados y documentación

El informe principal está en:

`report/INFORME_TECNICO.md`

Incluye metodología, resultados, análisis de rendimiento, latencias, recursos, planes de ejecución, validaciones funcionales y limitaciones.

Los resultados oficiales originales se conservan en:

`results/raw/formal/`

El CSV compatible y las gráficas se encuentran en `report/`.

## Requisitos previos

- Windows con WSL2 y Ubuntu, o un entorno Linux compatible.
- Docker Desktop o Docker Engine.
- Docker Compose v2.
- Python 3.12 o superior.
- Acceso a los recursos de CPU y memoria definidos en los perfiles.

## Preparación del entorno

1. Clonar el repositorio.
2. Crear el archivo local `.env` a partir de `.env.example`.
3. Sustituir los valores de ejemplo por credenciales locales.
4. Instalar las dependencias Python:

```powershell
python -m pip install -r requirements.txt
5. Generar o disponer del dataset y realizar las importaciones antes de ejecutar el benchmark.

No subir `.env` ni credenciales reales al repositorio.

## Lanzadores

Se incluyen dos lanzadores para automatizar la matriz:

- `scripts/run_benchmarks.ps1`: Windows PowerShell.
- `scripts/run_benchmarks.sh`: Bash en Linux o WSL.

Ambos distinguen entre modo de prueba (`Smoke`) y campaña oficial (`ConfirmOfficial`). La ejecución oficial requiere confirmación explícita.

No ejecutar una campaña oficial sin revisar previamente el perfil, los servicios activos y la configuración de recursos.

## Reproducibilidad e integridad

Los resultados originales, las latencias y las métricas se conservan separados de los archivos derivados para el informe.

Los archivos generados para compatibilidad y visualización no sustituyen los datos originales.

El dataset puede verificarse mediante el SHA-256 documentado en este README y en las evidencias.

## Estado del proyecto

El informe y el análisis de la campaña disponible están elaborados. La matriz completa de 108 ejecuciones sigue siendo el objetivo experimental total, pero no debe confundirse con las 33 ejecuciones válidas actualmente documentadas.

Este repositorio conserva tanto los resultados disponibles como las limitaciones necesarias para interpretar correctamente el experimento.