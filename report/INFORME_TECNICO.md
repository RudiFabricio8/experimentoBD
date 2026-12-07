# Informe técnico: MongoDB frente a PostgreSQL JSONB bajo contención

**Proyecto:** Bases de Datos en la Nube, IT2iD 2026 | **Corte:** 2026-12-07 UTC | **Estado:** resultados parciales auditados

## Resumen ejecutivo

La evidencia actual contiene **116 repeticiones oficiales válidas de 162 planificadas**. Cobertura por perfil: A: 51/54 válidas, 3 fallidas y 0 pendientes; B: 49/54 válidas, 5 fallidas y 0 pendientes; C: 16/54 válidas, 0 fallidas y 38 pendientes. Hay 8 intentos terminales sin resultado válido y 38 posiciones aún no ejecutadas. La campaña se detuvo a solicitud del usuario después de completar Mongodb Q2 perfil C concurrencia 50 constrained, repetición 1; por tanto, el estudio se presenta como parcial y no se atribuye cobertura a ejecuciones ausentes.

El conjunto de datos y la equivalencia funcional de Q1 y Q2 están verificados. Se conservaron latencias por operación, QPS, telemetría, planes y logs. Los intentos terminales fallidos fueron: Postgresql Q1 perfil A c50, repetición(es) 1, 2, 3; Postgresql Q1 perfil B c10, repetición(es) 2; Postgresql Q1 perfil B c50, repetición(es) 1, 2, 3; Postgresql Q2 perfil B constrained c1, repetición(es) 1. Los cierres anormales de PostgreSQL se describen según los logs; `OOMKilled=false` y no se atribuye OOM ni una causa raíz no probada. La cobertura parcial de C impide una comparación completa bajo contención severa.

## 1. Especificaciones del host y del entorno Docker

- Entorno capturado 2026-12-06T21:22:01.665334+00:00: Windows-10-10.0.19045-SP0, Python 3.13.2, Docker cliente/servidor 29.9.2/29.9.2, Compose 5.6.1, cgroups v2; VM Docker 8 CPU y 7.703 GiB.
- Motores observados: MongoDB 8.0.34 y PostgreSQL 16.15. Monitoreo: Prometheus (scrape de 1 s), ghcr.io/google/cadvisor:v0.61.1 y prom/node-exporter:v1.9.1.
- Node Exporter observa la VM Linux de WSL2 visible para Docker, no todos los contadores de Windows. No se incluyen credenciales locales.

| Perfil | CPU | Memoria | Límite memoria + swap |
|---|---:|---:|---:|
| A - profile-a | 4 CPU | 4096m | 4096m |
| B - profile-b | 2 CPU | 2048m | 2048m |
| C - profile-c | 1 CPU | 1024m | 1024m |

El perfil A es un baseline controlado de 4 CPU y 4 GiB, no un entorno sin límites. En este Docker Desktop con cgroups v2 no se expone `MemorySwappiness`; se valida que memoria y memoria+swap sean iguales, sin allowance adicional. En cgroups v1 se exige swappiness 0.

## 2. Método de medición y verificación del baseline

- Dataset sintético: 500,000 órdenes y 1,500,000 ítems; semilla 20261031; SHA-256 `b747bdfea2eb07770c91277133cd9536b6b7bc2a0b044bb1f55da20d44476c9b`. Importaciones verificadas: PostgreSQL 500,000; MongoDB 500,000. Los manifiestos indican el mismo hash.
- Equivalencia funcional registrada como `success`: Q1 retorna 32 grupos equivalentes y Q2 1,000 filas equivalentes.
- Q1: desanidar `items`, filtro `price > 50`, agrupar por país/categoría, calcular suma y promedio de `qty * price` y contar ítems.
- Q2: filtrar pagos `completed` y timestamp desde 2026-01-01, ordenar `payment.final_total` descendentemente y `order_id` ascendentemente, devolver Top-1000. Las fechas sintéticas usan UTC ISO-8601 de formato fijo; ambos motores comparan el mismo umbral de cadena indexable.
- Variantes Q2: limitada (`allowDiskUse=false` en MongoDB; `work_mem=4MB` en PostgreSQL) y ampliada (`true`; `64MB`). No hay índice previo sobre `final_total`.
- Por repetición: flush de caché Linux, warmup 60 s, medición configurada 300 s y cooldown 60 s. Las corridas son secuenciales. Prometheus scrapea cada segundo; el runner consulta el intervalo medido con step de 5 s. Los planes se capturan después de medir.
- La matriz refinada contiene 54 repeticiones Q1 y 108 Q2 (dos variantes): 162 en total.

## 3. Resultados consolidados

### Cobertura de ejecución

| Perfil | Válidas | Fallidas sin resultado válido | No ejecutadas | Planificadas |
|---|---:|---:|---:|---:|
| A | 51/54 | 3 | 0 | 54 |
| B | 49/54 | 5 | 0 | 54 |
| C | 16/54 | 0 | 38 | 54 |
| **Total** | **116/162** | **8** | **38** | **162** |

El CSV bruto contiene 117 filas oficiales y 1 fila(s) `REVIEW`. La fila antigua de MongoDB Q1 B c50 r1 se invalidó por el healthcheck costoso; la repetición corregida se conserva como SUCCESS. La fila revisada queda visible para auditoría pero no cuenta dos veces.

### Rendimiento (mediana entre repeticiones válidas)

| Motor | Perfil | Query | Variante | Clientes | n/3 | QPS | P50 ms | P95 ms | P99 ms |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| mongodb | A | Q1 | - | 1 | 3/3 | 0.31 | 3,180.80 | 3,771.81 | 4,048.62 |
| postgresql | A | Q1 | - | 1 | 3/3 | 0.09 | 11,762.63 | 18,424.05 | 19,256.35 |
| mongodb | A | Q1 | - | 10 | 3/3 | 0.53 | 18,748.66 | 21,654.58 | 22,699.71 |
| postgresql | A | Q1 | - | 10 | 3/3 | 0.06 | 168,776.63 | 190,095.91 | 199,872.11 |
| mongodb | A | Q1 | - | 50 | 3/3 | 0.46 | 109,450.24 | 117,245.97 | 118,829.02 |
| mongodb | A | Q2 | constrained | 1 | 3/3 | 1.34 | 725.58 | 884.19 | 981.63 |
| postgresql | A | Q2 | constrained | 1 | 3/3 | 2.92 | 329.01 | 443.24 | 524.00 |
| mongodb | A | Q2 | constrained | 10 | 3/3 | 2.35 | 4,168.53 | 5,577.69 | 6,083.50 |
| postgresql | A | Q2 | constrained | 10 | 3/3 | 2.48 | 3,298.22 | 6,935.80 | 7,202.20 |
| mongodb | A | Q2 | constrained | 50 | 3/3 | 2.30 | 21,689.33 | 27,390.91 | 29,353.02 |
| postgresql | A | Q2 | constrained | 50 | 3/3 | 2.86 | 19,061.11 | 22,088.00 | 23,385.50 |
| mongodb | A | Q2 | expanded | 1 | 3/3 | 1.31 | 738.34 | 901.01 | 984.78 |
| postgresql | A | Q2 | expanded | 1 | 3/3 | 3.12 | 316.07 | 399.47 | 449.38 |
| mongodb | A | Q2 | expanded | 10 | 3/3 | 2.37 | 4,103.71 | 5,406.38 | 6,001.22 |
| postgresql | A | Q2 | expanded | 10 | 3/3 | 2.74 | 3,025.71 | 6,277.51 | 6,598.57 |
| mongodb | A | Q2 | expanded | 50 | 3/3 | 2.21 | 22,353.71 | 28,390.05 | 31,189.82 |
| postgresql | A | Q2 | expanded | 50 | 3/3 | 2.84 | 19,297.11 | 22,453.75 | 23,564.79 |
| mongodb | B | Q1 | - | 1 | 3/3 | 0.29 | 3,428.18 | 3,975.52 | 4,137.77 |
| postgresql | B | Q1 | - | 1 | 3/3 | 0.07 | 15,712.42 | 23,682.23 | 23,929.27 |
| mongodb | B | Q1 | - | 10 | 3/3 | 0.19 | 52,478.83 | 60,477.14 | 63,670.85 |
| postgresql | B | Q1 | - | 10 | 2/3 | 0.04 | 240,008.30 | 298,099.23 | 309,902.61 |
| mongodb | B | Q1 | - | 50 | 3/3 | 0.19 | 257,111.36 | 285,400.40 | 290,707.00 |
| mongodb | B | Q2 | constrained | 1 | 3/3 | 0.26 | 3,829.19 | 4,176.16 | 4,276.05 |
| postgresql | B | Q2 | constrained | 1 | 2/3 | 2.38 | 409.32 | 514.60 | 579.69 |
| mongodb | B | Q2 | constrained | 10 | 3/3 | 0.47 | 21,150.67 | 23,080.14 | 23,204.22 |
| postgresql | B | Q2 | constrained | 10 | 3/3 | 1.17 | 6,599.59 | 15,888.48 | 16,979.37 |
| mongodb | B | Q2 | constrained | 50 | 3/3 | 0.51 | 82,997.28 | 157,816.28 | 160,381.47 |
| postgresql | B | Q2 | constrained | 50 | 3/3 | 1.11 | 49,163.37 | 56,338.05 | 58,830.71 |
| mongodb | B | Q2 | expanded | 1 | 3/3 | 0.26 | 3,754.31 | 4,155.23 | 4,421.60 |
| postgresql | B | Q2 | expanded | 1 | 3/3 | 2.23 | 433.11 | 566.54 | 666.23 |
| mongodb | B | Q2 | expanded | 10 | 3/3 | 0.48 | 20,555.34 | 23,944.73 | 23,980.82 |
| postgresql | B | Q2 | expanded | 10 | 3/3 | 1.00 | 7,894.76 | 16,923.39 | 17,796.31 |
| mongodb | B | Q2 | expanded | 50 | 3/3 | 0.45 | 79,728.82 | 174,973.68 | 176,873.43 |
| postgresql | B | Q2 | expanded | 50 | 3/3 | 1.14 | 47,449.84 | 54,719.24 | 57,540.62 |
| mongodb | C | Q1 | - | 1 | 3/3 | 0.27 | 3,728.12 | 4,075.50 | 4,277.64 |
| mongodb | C | Q1 | - | 10 | 3/3 | 0.09 | 111,305.49 | 129,304.51 | 131,335.40 |
| mongodb | C | Q1 | - | 50 | 3/3 | 0.09 | 540,986.96 | 551,890.05 | 552,071.78 |
| mongodb | C | Q2 | constrained | 1 | 3/3 | 0.04 | 23,191.00 | 25,150.21 | 25,158.28 |
| mongodb | C | Q2 | constrained | 10 | 3/3 | 0.07 | 139,019.16 | 150,995.45 | 151,027.42 |
| mongodb | C | Q2 | constrained | 50 | 1/3 | 0.06 | 855,048.71 | 878,958.14 | 879,716.51 |

### Recursos y estabilidad

| Motor | Perfil | Query | Variante | Clientes | n/3 | CFS throttling % | CFS s estimados | RSS máx MiB | Spill runs | OOM delta | CPU s/1k docs | RSS MiB/1k docs |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mongodb | A | Q1 | - | 1 | 3/3 | 0.00 | 0.00 | 787.05 | 0 | 0 | 0.66186 | 1.5741 |
| postgresql | A | Q1 | - | 1 | 3/3 | 0.00 | 0.00 | 97.08 | 3 | 0 | 0.44431 | 0.1942 |
| mongodb | A | Q1 | - | 10 | 3/3 | 99.85 | 1,135.71 | 847.46 | 0 | 0 | 2.45818 | 1.6949 |
| postgresql | A | Q1 | - | 10 | 3/3 | 14.34 | 60.87 | 549.38 | 3 | 0 | 0.51604 | 1.0988 |
| mongodb | A | Q1 | - | 50 | 3/3 | 99.97 | 1,237.17 | 1,065.45 | 0 | 0 | 2.67176 | 2.1309 |
| mongodb | A | Q2 | constrained | 1 | 3/3 | 0.00 | 0.00 | 1,009.85 | 0 | 0 | 1.29648 | 4.0384 |
| postgresql | A | Q2 | constrained | 1 | 3/3 | 0.04 | 0.00 | 33.29 | 0 | 0 | 1.73750 | 0.0666 |
| mongodb | A | Q2 | constrained | 10 | 3/3 | 99.94 | 1,112.38 | 1,012.31 | 0 | 0 | 4.83015 | 4.0483 |
| postgresql | A | Q2 | constrained | 10 | 3/3 | 99.94 | 971.88 | 175.09 | 0 | 0 | 2.41076 | 0.3502 |
| mongodb | A | Q2 | constrained | 50 | 3/3 | 99.88 | 1,154.92 | 1,019.04 | 0 | 0 | 4.97823 | 4.0752 |
| postgresql | A | Q2 | constrained | 50 | 3/3 | 99.97 | 1,012.36 | 579.27 | 0 | 0 | 2.47114 | 1.1585 |
| mongodb | A | Q2 | expanded | 1 | 3/3 | 0.00 | 0.00 | 982.78 | 0 | 0 | 1.29586 | 3.9302 |
| postgresql | A | Q2 | expanded | 1 | 3/3 | 0.03 | 0.00 | 35.29 | 0 | 0 | 1.73380 | 0.0706 |
| mongodb | A | Q2 | expanded | 10 | 3/3 | 99.90 | 1,109.57 | 989.31 | 0 | 0 | 4.81970 | 3.9563 |
| postgresql | A | Q2 | expanded | 10 | 3/3 | 99.91 | 981.89 | 173.05 | 0 | 0 | 2.40922 | 0.3461 |
| mongodb | A | Q2 | expanded | 50 | 3/3 | 99.94 | 1,159.54 | 1,099.92 | 0 | 0 | 5.00043 | 4.3986 |
| postgresql | A | Q2 | expanded | 50 | 3/3 | 99.96 | 1,005.41 | 576.23 | 0 | 0 | 2.46600 | 1.1525 |
| mongodb | B | Q1 | - | 1 | 3/3 | 6.68 | 6.03 | 844.49 | 0 | 0 | 0.66538 | 1.6890 |
| postgresql | B | Q1 | - | 1 | 3/3 | 13.14 | 22.95 | 97.45 | 3 | 0 | 0.36714 | 0.1949 |
| mongodb | B | Q1 | - | 10 | 3/3 | 99.94 | 1,869.40 | 847.46 | 0 | 0 | 1.29010 | 1.6949 |
| postgresql | B | Q1 | - | 10 | 2/3 | 31.06 | 325.92 | 547.44 | 2 | 0 | 0.53152 | 1.0949 |
| mongodb | B | Q1 | - | 50 | 3/3 | 100.00 | 3,065.00 | 799.13 | 0 | 0 | 2.10989 | 1.5983 |
| mongodb | B | Q2 | constrained | 1 | 3/3 | 0.00 | 0.00 | 892.35 | 0 | 0 | 1.27695 | 3.5685 |
| postgresql | B | Q2 | constrained | 1 | 2/3 | 99.98 | 268.34 | 35.59 | 0 | 0 | 1.19887 | 0.0712 |
| mongodb | B | Q2 | constrained | 10 | 3/3 | 100.00 | 1,399.41 | 757.57 | 0 | 0 | 2.47143 | 3.0296 |
| postgresql | B | Q2 | constrained | 10 | 3/3 | 99.97 | 1,588.48 | 174.79 | 0 | 0 | 1.21437 | 0.3496 |
| mongodb | B | Q2 | constrained | 50 | 3/3 | 99.96 | 2,290.45 | 792.09 | 0 | 0 | 3.20805 | 3.1676 |
| postgresql | B | Q2 | constrained | 50 | 3/3 | 100.00 | 1,652.10 | 572.86 | 0 | 0 | 1.26946 | 1.1457 |
| mongodb | B | Q2 | expanded | 1 | 3/3 | 0.00 | 0.00 | 790.03 | 0 | 0 | 1.27647 | 3.1594 |
| postgresql | B | Q2 | expanded | 1 | 3/3 | 99.95 | 267.51 | 33.24 | 0 | 0 | 1.19909 | 0.0665 |
| mongodb | B | Q2 | expanded | 10 | 3/3 | 100.00 | 1,406.84 | 722.64 | 0 | 0 | 2.49583 | 2.8899 |
| postgresql | B | Q2 | expanded | 10 | 3/3 | 99.97 | 1,584.42 | 174.89 | 0 | 0 | 1.21054 | 0.3498 |
| mongodb | B | Q2 | expanded | 50 | 3/3 | 99.98 | 2,514.67 | 799.53 | 0 | 0 | 3.51184 | 3.1974 |
| postgresql | B | Q2 | expanded | 50 | 3/3 | 100.00 | 1,686.08 | 573.95 | 0 | 0 | 1.29486 | 1.1479 |
| mongodb | C | Q1 | - | 1 | 3/3 | 94.42 | 12.16 | 483.33 | 0 | 0 | 0.60088 | 0.9667 |
| mongodb | C | Q1 | - | 10 | 3/3 | 100.00 | 2,336.99 | 438.38 | 0 | 0 | 0.68426 | 0.8768 |
| mongodb | C | Q1 | - | 50 | 3/3 | 100.00 | 3,794.65 | 607.20 | 0 | 0 | 1.10247 | 1.2144 |
| mongodb | C | Q2 | constrained | 1 | 3/3 | 99.21 | 32.10 | 579.08 | 0 | 0 | 1.22733 | 2.3158 |
| mongodb | C | Q2 | constrained | 10 | 3/3 | 100.00 | 2,150.15 | 478.55 | 0 | 0 | 1.62854 | 1.9137 |
| mongodb | C | Q2 | constrained | 50 | 1/3 | 100.00 | 5,937.51 | 558.85 | 0 | 0 | 3.51413 | 2.2349 |

El throttling en segundos se estima multiplicando la tasa por la duración observada; no es CPU perdida. El porcentaje CFS es la fracción de periodos con throttling. RSS es la memoria residente máxima muestreada por contenedor. CPU y RSS por 1,000 usan documentos examinados según el plan. `n/3` muestra la base real: no se imputan valores para repeticiones fallidas o ausentes.

Los CSV interoperables mantienen exactamente las 14 columnas del playbook. `benchmark_results_compatible.csv` contiene Q1 y Q2 limitada; `benchmark_results_compatible_q2_expanded.csv` añade Q2 ampliada sin inventar columnas. El nombre separa esa variante. En ambos archivos las 162 posiciones quedan clasificadas como `OK`, `SPILL`, `ERROR`, `OOM` o `NOT_RUN`, y métricas faltantes permanecen vacías. `benchmark_results_enriquecido.csv` retiene la variante y las métricas adicionales.

## 4. Análisis gráfico

Las gráficas usan ejecuciones oficiales válidas y medianas por repetición. Los espacios indican datos ausentes; no se interpolan ni se sustituyen con cero.

### Perfil A: P99 de Q1

![P99 Q1, perfil A](figures_refined/p99_q1_a.png)

### Perfil A: P99 de Q2

![P99 Q2, perfil A](figures_refined/p99_q2_a.png)

### Perfil A: throttling CFS frente a QPS

![### Perfil A: throttling CFS frente a QPS](figures_refined/throttling_vs_qps_a.png)

### Perfil A: RSS máximo frente a concurrencia

![### Perfil A: RSS máximo frente a concurrencia](figures_refined/rss_a.png)

### Perfil B: P99 de Q1

![P99 Q1, perfil B](figures_refined/p99_q1_b.png)

### Perfil B: P99 de Q2

![P99 Q2, perfil B](figures_refined/p99_q2_b.png)

### Perfil B: throttling CFS frente a QPS

![### Perfil B: throttling CFS frente a QPS](figures_refined/throttling_vs_qps_b.png)

### Perfil B: RSS máximo frente a concurrencia

![### Perfil B: RSS máximo frente a concurrencia](figures_refined/rss_b.png)

### Perfil C: P99 de Q1

![P99 Q1, perfil C](figures_refined/p99_q1_c.png)

### Perfil C: P99 de Q2

![P99 Q2, perfil C](figures_refined/p99_q2_c.png)

### Perfil C: throttling CFS frente a QPS

![### Perfil C: throttling CFS frente a QPS](figures_refined/throttling_vs_qps_c.png)

### Perfil C: RSS máximo frente a concurrencia

![### Perfil C: RSS máximo frente a concurrencia](figures_refined/rss_c.png)

## 5. Planes de ejecución

Cada corrida válida guarda el plan JSON: PostgreSQL `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` y MongoDB `explain` con `executionStats`. El plan explica operadores y trabajo, pero su ejecución diagnóstica es individual y no sustituye las latencias del runner.

- **Agregación Q1, PostgreSQL A, c1, r1:** 32 filas finales; 221,596 bloques temporales leídos y 221,833 escritos; tiempo EXPLAIN 27,672.01 ms. Árbol raíz: `Aggregate`. Plan: `plans\plan_official_postgresql_Q1_A_c1_r1_constrained_20261206_035153_259126_b04885.json`.

- **Top-K Q2, PostgreSQL A, c1, r1:** 1,000 filas finales; 0 bloques temporales leídos y 0 escritos; tiempo EXPLAIN 315.06 ms. Árbol raíz: `Limit`. Plan: `plans\plan_official_postgresql_Q2_A_c1_r1_expanded_20261206_060557_950126_e92af0.json`.

- MongoDB Q1 muestra `COLLSCAN` sobre el conjunto y expansión de arreglos; MongoDB Q2 puede usar el índice temporal y recuperar documentos para los filtros/orden Top-K. Revise los executionStats JSON por cada condición.
- En PostgreSQL Q1 B c10/c50 el servidor terminó procesos y reingresó a recuperación; no se generó un plan oficial válido nuevo para esas repeticiones. Los planes de A se citan como referencia del camino, no como evidencia cuantitativa del perfil B.

## 6. Interpretación: memoria, spill, OOM y throttling

Interprete QPS, P95/P99, throttling y RSS por consulta y perfil, contrastando solo celdas emparejadas con repeticiones válidas. El aumento de clientes puede presionar CPU, memoria y buffers; el patrón observado depende del motor y la operación.

Los registros de fallos incluyen cierres inesperados del servidor PostgreSQL, conexiones interrumpidas y recuperación; Docker reportó `OOMKilled=false`. No hay base para asegurar que el OOM sea causa. Los contadores OOM agregados solo cubren las ejecuciones que produjeron telemetría válida.

El perfil C tiene cobertura parcial: 16/54 válidas, 0 fallidas y 38 pendientes. Las prevalidaciones fallidas tempranas del perfil A se resolvieron en intentos posteriores para esas claves; se conserva su log, pero no se cuentan como fallos terminales. Una ejecución MongoDB B Q1 c50 marcada REVIEW por probes `mongosh` se repitió tras sustituir el healthcheck por una comprobación TCP ligera; la salida corregida sí es válida. La lista de invalidaciones permanece en `evidence/benchmark/invalidated_runs.json`.

## 7. Recomendaciones técnicas para despliegues documentales en la nube

1. Elegir el motor según consultas predominantes; no declarar ganador general con una matriz incompleta.
2. Para Q1, vigilar cardinalidad de ítems intermedios, sort/group, bloques temporales y CPU por documento. Revisar planes antes y después de cambios.
3. Para Q2, dimensionar `allowDiskUse`/`work_mem` y medir ambas variantes como series separadas; no perder la variante al compartir el CSV.
4. Ajustar concurrencia con P95/P99, QPS, throttling, RSS, spill y OOM. Aplicar admisión/colas y alertas en producción.
5. Mantener el healthcheck ligero y conservar logs, planes y telemetría por corrida. Las ejecuciones fallidas son evidencia y no deben reemplazarse por cero.
6. Para responder la pregunta de severidad, reanudar únicamente claves ERROR/NOT_RUN y saltar las claves SUCCESS válidas. Diagnosticar los cierres PostgreSQL por separado antes de atribuirles causa raíz.

## Fuentes de requisitos

- Playbook de la actividad: “Contención de CPU y memoria en agregaciones JSON: MongoDB frente a PostgreSQL JSONB”, IT2iD, 2026.
- Material de sesión: “Medición de métricas en bases documentales: MongoDB frente a PostgreSQL JSONB bajo contención”, IT2iD, 2026.

## Artefactos y reproducibilidad

- Fuente editable: `report/INFORME_TECNICO.md`; PDF final: `output/pdf/INFORME_TECNICO.pdf`.
- Regenerar tablas/figuras/informe: `python scripts/generate_final_report.py`. Render PDF: `python scripts/render_report_pdf.py` (ReportLab).
- Raw oficial, campaign log, JSON de planes y logs: `results/raw/formal_refined/`.
- CSV fijos del playbook: `report/benchmark_results_compatible.csv`, `report/benchmark_results_compatible_q2_expanded.csv`; telemetría adicional: `report/benchmark_results_enriquecido.csv`.
- Consolidado/cobertura/gráficas: `report/resultados_consolidados_refinados.csv`, `report/cobertura_matriz_refinada.csv`, `report/figures_refined/`.
- Fuentes de integridad y método: `evidence/dataset/`, `evidence/benchmark/`, `evidence/environment/` y `config/profiles/`.

**Conclusión.** La infraestructura, la semilla y hash del dataset, la equivalencia Q1/Q2 y la instrumentación están documentados. La evidencia actual permite presentar resultados parciales reproducibles de A, B y C, pero no responde la matriz completa ni caracteriza todos los motores y variantes bajo contención severa. El reporte preserva esa limitación y no extrapola a las posiciones faltantes.
