# Benchmark MongoDB frente a PostgreSQL JSONB

Proyecto de IT2iD para comparar agregaciones JSON bajo límites de CPU y memoria de Docker cgroups v2. La campaña refinada alinea las consultas con el playbook y conserva separado el historial oficial anterior.

## Componentes

- MongoDB 8.0.34 y PostgreSQL 16.15 con JSONB.
- Perfiles A/B/C: 4 CPU + 4096 MiB, 2 CPU + 2048 MiB, 1 CPU + 1024 MiB; MEMORY_SWAP_LIMIT coincide con MEMORY_LIMIT para no permitir swap adicional. En Docker Desktop con cgroups v2, Docker no expone MemorySwappiness; el validador verifica la igualdad de límites. En cgroups v1 se exige swappiness 0.
- Prometheus con intervalo de 1 s, cAdvisor 0.61.1 y Node Exporter.
- El healthcheck de MongoDB solo comprueba el socket TCP con Bash; el runner verifica el ping autenticado antes de cada ejecución. Así se evita lanzar mongosh durante la ventana medida.
- Q1: unwind, filtro price > 50, suma y promedio de qty por price por país y categoría.
- Q2: pagos completados desde 2026, orden por final_total y Top-1000. Se ejecutan dos variantes: MongoDB allowDiskUse=false/true; PostgreSQL work_mem=4MB/64MB.
- Tres concurrencias (1, 10, 50) y tres repeticiones.

## Dataset

El generador produce 500 000 órdenes y 1 500 000 ítems con semilla 20261031. El SHA-256 oficial es:

    b747bdfea2eb07770c91277133cd9536b6b7bc2a0b044bb1f55da20d44476c9b

El JSONL no se versiona por su tamaño. Se conserva su manifiesto y se puede regenerar localmente.

## Preparar el entorno en Windows / PowerShell

1. Copia .env.example a .env y reemplaza los dos valores de contraseña por claves locales aleatorias distintas. .env está excluido de Git.
2. Instala dependencias: python -m pip install -r requirements.txt.
3. Levanta los cinco servicios:

    docker compose --profile mongodb --profile postgresql --profile monitoring up -d

4. Genera e importa los datos:

    python scripts/synthetic_data_generator.py --count 500000 --seed 20261031 --output orders.jsonl
    python scripts/import_postgresql.py
    python scripts/import_mongodb.py
    python scripts/validate_query_equivalence.py

La validación debe confirmar 32 grupos de Q1 y 1 000 filas de Q2 equivalentes entre motores.

## Campaña refinada

La matriz completa incluye 54 ejecuciones de Q1 y 108 de Q2 (dos variantes), para 162 mediciones oficiales. Cada medición vacía la caché Linux, calienta 60 s, mide 300 s, recoge Prometheus durante esa ventana y espera 60 s. El controlador registra progreso y fallos, y se puede reanudar: omite condiciones SUCCESS. La opción `--skip-failed` conserva y omite celdas cuyo último intento falló, para priorizar celdas sin datos y evitar repetir fallos conocidos.

    python scripts/run_campaign_refined.py --dry-run
    python scripts/run_campaign_refined.py

También se puede usar scripts/run_benchmarks.ps1 en PowerShell o scripts/run_benchmarks.sh en Bash/WSL. Revisa los healthchecks y que evidence/benchmark/query_equivalence.json tenga estado success antes de la campaña larga.

## Resultados y evidencia

- `results/raw/formal_refined/benchmark_results.csv`: resultados oficiales originales; `campaign_log.csv`, logs y planes conservan fallos y trazabilidad.
- `report/benchmark_results_compatible.csv`: esquema exacto de 14 columnas del playbook para Q1 y Q2 limitada.
- `report/benchmark_results_compatible_q2_expanded.csv`: mismas 14 columnas para Q2 ampliada, separada por variante sin agregar columnas.
- `report/benchmark_results_enriquecido.csv`: resultados válidos con variante Q2, telemetría, planes y métricas normalizadas.
- `report/resultados_consolidados_refinados.csv` y `report/cobertura_matriz_refinada.csv`: medianas por condición y cobertura de las 54 condiciones/162 repeticiones.
- `report/figures_refined/`: P99, throttling CFS frente a QPS y RSS máximo por perfil.
- `report/INFORME_TECNICO.md`: informe editable con las siete secciones requeridas.
- `output/pdf/INFORME_TECNICO.pdf`: versión PDF del mismo informe.
- `evidence/benchmark/matriz_refinada_planificada.json`: definición y estado del corte de la matriz prevista.

Para regenerar los artefactos analíticos a partir de resultados ya guardados y luego renderizar el PDF, sin volver a ejecutar el benchmark:

    python scripts/generate_final_report.py
    python scripts/render_report_pdf.py

La matriz completa requiere 162 repeticiones oficiales. El corte actualizado contiene 116 válidas, ocho intentos terminales sin resultado válido y 38 sin ejecutar: A tiene 51/54 válidas, B 49/54 y C 16/54. La campaña se detuvo después de guardar MongoDB Q2, perfil C, concurrencia 50, repetición 1. Algunas celdas PostgreSQL fallaron por cierres del servidor; el informe conserva sus logs y limita las conclusiones a la cobertura disponible. Los resultados históricos de `results/raw/formal/` permanecen separados. Docker Desktop informa la VM Linux de WSL2, por lo que Node Exporter mide esa VM, no todos los contadores de Windows.
