# Informe técnico: Evaluación comparativa de rendimiento de MongoDB y PostgreSQL para consultas sobre documentos JSON

**Proyecto:** Benchmark de bases de datos documentales JSON  
**Entorno:** Windows 10, Docker Desktop y WSL2  
**Motores evaluados:** MongoDB 8.0.34 y PostgreSQL 16.15  
**Dataset:** 500,000 documentos JSON  
**Campaña:** Perfil A, 33 ejecuciones oficiales válidas de 36 previstas

---

## Resumen ejecutivo

Se realizó una evaluación comparativa de MongoDB y PostgreSQL para analizar su comportamiento al procesar documentos JSON mediante dos consultas representativas: Q1, orientada a agregaciones sobre arreglos anidados, y Q2, enfocada en filtrado, ordenamiento y limitación de resultados.

Ambos motores procesaron el mismo conjunto de 500,000 documentos, con aproximadamente 1.5 millones de elementos anidados. Las pruebas se ejecutaron bajo un perfil de recursos controlado de 4 CPU y 4 GiB de memoria por contenedor.

La campaña produjo 33 ejecuciones oficiales válidas de las 36 previstas. Las 33 ejecuciones registradas finalizaron con estado `SUCCESS`, sin errores de consulta ni inconsistencias en los resultados. La condición PostgreSQL Q1 con concurrencia 50 no pudo completarse debido a terminaciones anormales de procesos internos del servidor.

Los resultados muestran que no existe un motor universalmente superior: MongoDB obtuvo mejor rendimiento en Q1, mientras que PostgreSQL destacó en Q2, especialmente con concurrencia 1.

Se identificaron diferencias importantes en el consumo de recursos, la estabilidad de las latencias y los planes de ejecución. También se documentó una limitación temporal en la captura de métricas Prometheus: sus series incluyen el calentamiento y la preparación de la ejecución, no exclusivamente los 300 segundos de medición.

## 1. Especificaciones del host y entorno Docker

### 1.1 Hardware y software del host

| Componente | Especificación |
|---|---|
| Sistema operativo | Windows 10, versión 10.0.19045 |
| Procesador | Intel Core i7-6820HQ @ 2.70 GHz |
| Núcleos físicos | 4 |
| Procesadores lógicos | 8 |
| Memoria RAM | 15.89 GB |
| Terminal | PowerShell 5.1 |
| Docker Desktop | 4.55.0 |
| Docker Engine | 29.1.3 |
| Docker Compose | 2.40.3-desktop.1 |
| Entorno Linux | WSL2 |
| Kernel WSL2 | 6.18.54.1-microsoft-standard-WSL2 |
| Sistema de archivos Docker | overlayfs |
| Control de recursos | cgroup v2 |

El entorno Docker utiliza Linux sobre WSL2. La información inicial del diagnóstico registró 8 CPU disponibles y aproximadamente 7.703 GiB disponibles en el entorno Linux.

### 1.2 Contenedores evaluados

| Servicio | Imagen | Función |
|---|---|---|
| MongoDB | mongo:8.0.34 | Motor documental |
| PostgreSQL | postgres:16.15 | Motor relacional con JSONB |
| Prometheus | Configuración del proyecto | Recolección de métricas |
| cAdvisor | gcr.io/cadvisor/cadvisor:v0.49.2 | Métricas de contenedores |

Prometheus y cAdvisor permanecieron disponibles durante las ejecuciones para recolectar información de recursos.

### 1.3 Perfil de recursos

La campaña oficial utilizó exclusivamente el perfil A:

| Recurso | Límite |
|---|---:|
| CPU | 4 CPU |
| Memoria | 4096 MiB |
| Memory swap | 4096 MiB |

Los límites fueron verificados mediante la configuración de Docker. Ambos motores utilizaron los mismos límites de CPU y memoria.

El hecho de que Docker mostrara `CpuQuota=0` y `CpuPeriod=0` no significa que no existiera límite de CPU: la restricción se configuró mediante `NanoCpus=4000000000`.

## 2. Método de medición y verificación del baseline

### 2.1 Dataset

Se utilizó un conjunto sintético de 500,000 órdenes en formato JSON Lines.

| Característica | Valor |
|---|---:|
| Documentos | 500,000 |
| Elementos anidados | 1,500,000 |
| Promedio de elementos por documento | 3 |
| Tamaño del archivo | 497,440,018 bytes |
| Tamaño aproximado | 474.4 MiB |
| Tiempo de generación | 94.039 s |
| Semilla aleatoria | 20261031 |

El dataset fue generado con una semilla fija para mantener la reproducibilidad.

El archivo original y las importaciones fueron verificadas mediante SHA-256:

`b747bdfea2eb07770c91277133cd9536b6b7bc2a0b044bb1f55da20d44476c9b`

### 2.2 Importación y verificación

**MongoDB**

- Versión 8.0.34.
- Base de datos y colección: `benchmark.orders`.
- Documentos importados: 500,000.
- Fallos de importación: 0.
- Tiempo de importación: 269.09 segundos.
- Índices: `_id_`, `idx_timestamp` y `idx_order_id`.

**PostgreSQL**

- Versión 16.15.
- Base de datos: `benchmark`.
- Tabla: `orders`.
- Columna documental: `data JSONB`.
- Documentos insertados y verificados: 500,000.
- Tamaño de tabla sin índices: aproximadamente 734 MB.
- Tamaño total con índices: aproximadamente 792 MB.
- Índices: clave primaria, `idx_order_id` y `idx_timestamp`.
- Tiempo de importación: 115.607 segundos.

Las verificaciones confirmaron que ambos motores contenían los 500,000 documentos esperados.

### 2.3 Consultas evaluadas

**Q1: agregación de elementos anidados**

Consulta orientada a:

- Descomponer los arreglos de elementos de cada orden.
- Filtrar elementos cuyo precio sea superior a 50.
- Agrupar por país y categoría.
- Calcular importes totales, precio promedio y cantidad de elementos.
- Ordenar los resultados.

En MongoDB se utilizó una pipeline de agregación con `$unwind`, `$match`, `$group`, `$project` y `$sort`.

En PostgreSQL se utilizó `jsonb_array_elements`, `CROSS JOIN LATERAL`, agregaciones y ordenamiento.

**Q2: filtrado y ordenamiento**

Consulta orientada a:

- Filtrar órdenes con estado de pago `completed`.
- Aplicar una condición temporal desde el 1 de enero de 2026.
- Proyectar identificadores y el importe final.
- Ordenar por importe descendente y número de orden ascendente.
- Limitar los resultados a 1,000 documentos.

### 2.4 Matriz experimental

La configuración estableció:

| Parámetro | Valores |
|---|---|
| Motores | MongoDB y PostgreSQL |
| Consultas | Q1 y Q2 |
| Perfil | A |
| Concurrencia | 1, 10 y 50 |
| Repeticiones | 3 |
| Calentamiento | 60 segundos |
| Medición configurada | 300 segundos |
| Enfriamiento | 60 segundos |

Se planificaron 36 ejecuciones:

2 motores × 2 consultas × 3 niveles de concurrencia × 3 repeticiones.

Las ejecuciones se realizaron secuencialmente para evitar competencia entre motores por los recursos compartidos.

### 2.5 Estado de la campaña

| Indicador | Resultado |
|---|---:|
| Ejecuciones previstas | 36 |
| Ejecuciones oficiales válidas | 33 |
| Ejecuciones MongoDB | 18 |
| Ejecuciones PostgreSQL | 15 |
| Condiciones completas | 11 de 12 |
| Registros duplicados | 0 |
| Ejecuciones con errores de consulta | 0 |
| Ejecuciones con métricas Prometheus exitosas | 33 |

La única condición incompleta fue PostgreSQL Q1 con concurrencia 50. Se produjeron dos intentos fallidos y ninguno fue incorporado como resultado oficial válido.

### 2.6 Integridad de los resultados

Se verificó que:

- Las 33 ejecuciones tuvieran estado `SUCCESS`.
- Cada condición completada tuviera tres repeticiones.
- No existieran identificadores de ejecución duplicados.
- Los 33 archivos de latencias y los 33 archivos de métricas existieran y no estuvieran vacíos.
- La cantidad de muestras de latencia coincidiera con las operaciones completadas.
- Los valores numéricos fueran válidos.
- Las cinco métricas de recursos estuvieran presentes y sincronizadas por marca temporal.

Se encontraron 13,380 registros de métricas de recursos, distribuidos entre cinco variables y 2,676 marcas temporales.

### 2.7 Verificación funcional

Las salidas de ambos motores fueron comparadas:

| Consulta | MongoDB | PostgreSQL | Diferencias |
|---|---:|---:|---:|
| Q1 | 32 grupos | 32 grupos | 0 |
| Q2 | 1,000 resultados | 1,000 resultados | 0 |

La comparación confirmó resultados coincidentes en ambas consultas. También se verificó el orden determinista de los 1,000 resultados de Q2.

## 3. Resultados consolidados

Los siguientes valores representan promedios de las tres repeticiones válidas de cada condición.

### 3.1 Throughput y latencias

| Motor | Consulta | Concurrencia | Throughput (QPS) | P50 (ms) | P95 (ms) | P99 (ms) |
|---|---|---:|---:|---:|---:|---:|
| MongoDB | Q1 | 1 | 0.2771 | 3450.83 | 4316.92 | 6098.42 |
| MongoDB | Q1 | 10 | 0.5955 | 16656.28 | 19839.78 | 20940.10 |
| MongoDB | Q1 | 50 | 0.5788 | 85339.79 | 91450.93 | 93290.99 |
| MongoDB | Q2 | 1 | 1.0273 | 939.67 | 1161.53 | 1244.02 |
| MongoDB | Q2 | 10 | 2.5983 | 3707.06 | 5175.55 | 5747.32 |
| MongoDB | Q2 | 50 | 2.5159 | 19813.39 | 24176.22 | 26001.11 |
| PostgreSQL | Q1 | 1 | 0.0699 | 12823.40 | 24645.15 | 26239.56 |
| PostgreSQL | Q1 | 10 | 0.0337 | 312629.03 | 344540.92 | 347608.69 |
| PostgreSQL | Q1 | 50 | No completada | — | — | — |
| PostgreSQL | Q2 | 1 | 3.0740 | 314.24 | 402.67 | 470.39 |
| PostgreSQL | Q2 | 10 | 2.8041 | 2911.23 | 6380.76 | 7036.50 |
| PostgreSQL | Q2 | 50 | 2.8797 | 18778.56 | 22910.41 | 24390.83 |

### 3.2 Comparación de Q1

MongoDB obtuvo mayor throughput en las condiciones completadas:

- Concurrencia 1: aproximadamente 3.96 veces el throughput de PostgreSQL.
- Concurrencia 10: aproximadamente 17.67 veces el throughput de PostgreSQL.

PostgreSQL mostró latencias especialmente elevadas en Q1 con concurrencia 10. Su P99 promedio alcanzó aproximadamente 347.6 segundos.

No se dispone de una comparación válida para concurrencia 50 debido a los fallos del servidor PostgreSQL.

### 3.3 Comparación de Q2

PostgreSQL obtuvo el mayor throughput en las tres condiciones:

- Concurrencia 1: 3.0740 QPS frente a 1.0273 QPS de MongoDB.
- Concurrencia 10: 2.8041 QPS frente a 2.5983 QPS.
- Concurrencia 50: 2.8797 QPS frente a 2.5159 QPS.

La ventaja fue particularmente importante con concurrencia 1. A medida que aumentó la concurrencia, la diferencia se redujo.

### 3.4 Variabilidad entre repeticiones

El coeficiente de variación se calculó como la desviación estándar muestral dividida entre la media.

La mayoría de las condiciones presentó variabilidad baja, inferior al 5%, en varias de las métricas evaluadas.

Sin embargo, hubo excepciones importantes:

- MongoDB Q1, concurrencia 1: CV de P99 de 56.53%.
- MongoDB Q1, concurrencia 1: CV de P95 de 15.46%.
- PostgreSQL Q1, concurrencia 1 y 10: variabilidad elevada en throughput y percentiles.

Por tanto, los promedios deben interpretarse junto con su dispersión, especialmente para Q1.

## 4. Análisis gráfico

Para presentar los resultados de manera visual, se recomiendan tres gráficas principales.

### 4.1 P99 frente a concurrencia

Eje X: niveles de concurrencia 1, 10 y 50.

Eje Y: latencia P99 en milisegundos.

Se deben utilizar series independientes para MongoDB y PostgreSQL, separadas por consulta.

Esta gráfica permite observar el incremento de latencia al aumentar la concurrencia. Para PostgreSQL Q1, la serie debe finalizar en concurrencia 10 y señalar que la condición 50 no fue completada.

![Latencia P99 frente a concurrencia para Q1](figures/p99_q1.png)

![Latencia P99 frente a concurrencia para Q2](figures/p99_q2.png)

### 4.2 Throttling frente a throughput

Eje X: throughput en QPS.

Eje Y: porcentaje promedio de periodos de CPU con throttling.

Se recomienda diferenciar motor, consulta y nivel de concurrencia.

La métrica `cpu_throttled_periods_percent` representa la proporción de periodos CFS en los que ocurrió throttling. No representa directamente el porcentaje de capacidad de CPU perdida.

![Throttling de CPU frente a throughput](figures/throttling_vs_throughput.png)

### 4.3 Curva de memoria RSS o working set

Los datos disponibles corresponden a `memory_working_set_mib`, por lo que la gráfica debe titularse **Memoria working set frente a concurrencia**, no RSS.

Debe mostrar la media y, si es posible, el promedio de los máximos observados para cada condición.

No se debe presentar `memory_working_set_mib_max` como un máximo global instantáneo: corresponde al promedio de los máximos registrados por ejecución.

![Memoria working set frente a concurrencia](figures/working_set_vs_concurrency.png)

## 5. Planes de ejecución

### 5.1 MongoDB Q1

El plan oficial de `explain("executionStats")` registró:

| Indicador | Resultado |
|---|---:|
| Tiempo de ejecución | 4,732 ms |
| Documentos examinados | 500,000 |
| Claves examinadas | 0 |
| Documentos devueltos por el grupo | 32 |
| Elementos tras `$unwind` | 1,500,000 |
| Elementos tras el filtro | 1,224,226 |
| Uso de disco | No |
| Derrames a disco | 0 |

El plan utilizó un escaneo completo de colección (`COLLSCAN`).

La operación `$unwind` expandió los documentos para procesar los elementos individuales. Posteriormente, el filtro redujo el conjunto y la agrupación produjo 32 resultados.

La opción `allowDiskUse` estaba deshabilitada y el plan no reportó derrames a disco.

### 5.2 MongoDB Q2

El plan oficial registró:

| Indicador | Resultado |
|---|---:|
| Tiempo de ejecución | 1,171 ms |
| Documentos examinados | 250,060 |
| Claves examinadas | 250,060 |
| Resultados devueltos | 1,000 |
| Documentos que llegaron al sort | 187,424 |
| Uso de disco | No |
| Derrames a disco | 0 |

El plan utilizó el índice `idx_timestamp`, seguido de `FETCH` y ordenamiento.

Aunque se utilizó el índice temporal, el filtro de estado de pago requirió recuperar documentos. El ordenamiento se realizó en memoria mediante un sort limitado a los 1,000 resultados solicitados.

### 5.3 PostgreSQL Q1

El plan se obtuvo mediante `EXPLAIN (ANALYZE, BUFFERS)`.

Principales observaciones:

- Escaneo secuencial paralelo de los 500,000 documentos.
- Dos trabajadores paralelos planificados y ejecutados.
- Expansión de los arreglos mediante `jsonb_array_elements`.
- Aproximadamente 1,224,226 elementos procesados después del filtro.
- Agrupación final de 32 resultados.
- Uso de `GroupAggregate`, `Incremental Sort`, `Nested Loop` y `Gather Merge`.
- JIT habilitado.

| Indicador | Resultado |
|---|---:|
| Tiempo de ejecución | 11,693.090 ms |
| Filas finales | 32 |
| Bloques compartidos leídos | 93,729 |
| Bloques compartidos en caché | 306 |
| Bloques temporales leídos | 221,596 |
| Bloques temporales escritos | 221,833 |

El ordenamiento externo registró archivos temporales de aproximadamente 212–224 MiB por proceso, mientras que el ordenamiento incremental registró aproximadamente 57 MiB.

El volumen de bloques temporales escritos equivale aproximadamente a 1.69 GiB. Este valor representa escrituras temporales acumuladas, no el tamaño de un único archivo de spill.

El tiempo total de JIT fue aproximadamente 1,275 ms.

El plan evidencia un costo considerable al expandir, convertir y agregar los valores numéricos de los elementos JSONB.

### 5.4 PostgreSQL Q2

El plan se obtuvo mediante `EXPLAIN (ANALYZE, BUFFERS)`.

Se observaron dos ejecuciones diagnósticas:

- Primera: 2,867.568 ms.
- Segunda: 340.559 ms.

La segunda ejecución mostró un tiempo inferior, compatible con un efecto de caché. Estos tiempos son diagnósticos y no sustituyen los resultados oficiales del benchmark.

El plan realizó un escaneo de los documentos, utilizó paralelismo con dos trabajadores y aplicó un ordenamiento Top-N mediante heapsort.

No se observó derrame temporal a disco en el plan capturado. El ordenamiento utilizó aproximadamente 272–275 kB.

### 5.5 Comparación de planes

MongoDB Q1 y PostgreSQL Q1 examinaron el conjunto documental completo, pero sus estrategias internas fueron distintas.

MongoDB ejecutó una pipeline de agregación, mientras PostgreSQL expandió los arreglos JSONB mediante una función lateral y posteriormente realizó agrupación y ordenamiento.

En Q2, MongoDB aprovechó el índice temporal, aunque necesitó recuperar documentos para evaluar el estado de pago. PostgreSQL utilizó una estrategia paralela con escaneo y ordenamiento Top-N.

Los tiempos de `explain` son mediciones diagnósticas individuales y no deben confundirse con los promedios oficiales de las ejecuciones repetidas.

## 6. Interpretación: memoria, spill y throttling

### 6.1 Consumo de CPU

| Motor | Consulta | Concurrencia | CPU promedio (núcleos) | CPU máxima promedio |
|---|---|---:|---:|---:|
| MongoDB | Q1 | 1 | 1.032 | 1.194 |
| PostgreSQL | Q1 | 1 | 0.671 | 1.122 |
| MongoDB | Q1 | 10 | 3.978 | 4.531 |
| PostgreSQL | Q1 | 10 | 0.775 | 1.739 |
| MongoDB | Q1 | 50 | 4.025 | 4.511 |
| MongoDB | Q2 | 1 | 1.019 | 1.147 |
| PostgreSQL | Q2 | 1 | 2.700 | 3.058 |
| MongoDB | Q2 | 10 | 3.960 | 4.486 |
| PostgreSQL | Q2 | 10 | 3.960 | 4.483 |
| MongoDB | Q2 | 50 | 3.989 | 4.484 |
| PostgreSQL | Q2 | 50 | 3.980 | 4.485 |

Los valores de CPU máxima corresponden a promedios de máximos por ejecución y pueden superar ligeramente cuatro núcleos por la forma de agregación y muestreo de las métricas.

MongoDB Q1 y ambos motores en Q2 alcanzaron consumos promedio cercanos al límite de cuatro CPU con concurrencia alta.

PostgreSQL Q1 con concurrencia 10 presentó un comportamiento diferente: throughput reducido y latencias muy elevadas, aunque su CPU promedio registrada fue de 0.775 núcleos. Los datos disponibles no permiten establecer una causa única para este comportamiento.

### 6.2 Consumo de memoria

| Motor | Consulta | Concurrencia | Working set promedio (MiB) | Promedio de máximos (MiB) |
|---|---|---:|---:|---:|
| MongoDB | Q1 | 1 | 975.89 | 1123.80 |
| PostgreSQL | Q1 | 1 | 1176.97 | 1580.40 |
| MongoDB | Q1 | 10 | 1053.72 | 1179.95 |
| PostgreSQL | Q1 | 10 | 2403.03 | 3598.41 |
| MongoDB | Q1 | 50 | 1329.96 | 1401.76 |
| MongoDB | Q2 | 1 | 1252.85 | 1394.63 |
| PostgreSQL | Q2 | 1 | 960.82 | 965.86 |
| MongoDB | Q2 | 10 | 1259.96 | 1392.36 |
| PostgreSQL | Q2 | 10 | 998.71 | 1001.88 |
| MongoDB | Q2 | 50 | 1326.12 | 1417.48 |
| PostgreSQL | Q2 | 50 | 1106.82 | 1111.60 |

PostgreSQL Q1 con concurrencia 10 presentó el mayor consumo de memoria: aproximadamente 2.4 GiB de working set promedio y 3.6 GiB como promedio de máximos por ejecución.

Este comportamiento lo acercó al límite configurado de 4 GiB, aunque no se registraron eventos OOM.

### 6.3 Throttling de CPU

| Motor | Consulta | Concurrencia | Periodos con throttling (%) |
|---|---|---:|---:|
| MongoDB | Q1 | 1 | 0.01 |
| PostgreSQL | Q1 | 1 | 0 |
| MongoDB | Q1 | 10 | 92.77 |
| PostgreSQL | Q1 | 10 | 24.95 |
| MongoDB | Q1 | 50 | 93.71 |
| MongoDB | Q2 | 1 | 0 |
| PostgreSQL | Q2 | 1 | 0.01 |
| MongoDB | Q2 | 10 | 92.57 |
| PostgreSQL | Q2 | 10 | 96.42 |
| MongoDB | Q2 | 50 | 92.96 |
| PostgreSQL | Q2 | 50 | 97.48 |

Con concurrencia alta, ambos motores experimentaron throttling considerable en varias condiciones.

La métrica expresa la proporción de periodos CFS en los que hubo throttling. No equivale al porcentaje de capacidad de CPU perdida ni al tiempo total de CPU restringida.

La métrica `cpu_throttled_seconds_per_second` es una tasa y tampoco debe interpretarse como el total acumulado de segundos de throttling.

### 6.4 Memoria y derrames a disco

El plan PostgreSQL Q1 mostró ordenamientos externos y escrituras temporales considerables. Esto evidencia presión sobre la memoria disponible para operaciones de ordenamiento.

MongoDB Q1 no reportó derrames a disco con `allowDiskUse` deshabilitado. MongoDB Q2 tampoco reportó derrames.

PostgreSQL Q2 no presentó derrames temporales visibles en el plan diagnóstico.

No se registraron eventos OOM en las ejecuciones oficiales válidas.

### 6.5 Limitaciones de la captura temporal de recursos

La auditoría del ejecutor formal encontró que:

- `start_utc` se registra antes de conectar los trabajadores.
- El calentamiento se ejecuta antes de iniciar la medición de latencias.
- Los trabajadores miden durante al menos 300 segundos.
- `end_utc` se registra después de que finalizan todos los trabajadores.
- La consulta de Prometheus utiliza el intervalo entre `start_utc` y `end_utc`.
- El enfriamiento se ejecuta después de consultar y guardar las métricas.

En consecuencia, las series de Prometheus incluyen preparación y calentamiento, además de la medición. No representan exclusivamente la ventana de medición de 300 segundos.

La cobertura media entre primera y última muestra fue de 376.94 segundos para MongoDB y 428.67 segundos para PostgreSQL.

Por ello, las métricas de recursos deben interpretarse como observaciones de la ventana completa de ejecución previa al enfriamiento. No se deben atribuir exclusivamente a las operaciones contabilizadas durante la medición.

## 7. Recomendaciones técnicas para despliegues documentales en la nube

### 7.1 Elegir el motor según el patrón de consulta

Los resultados muestran que la elección depende de la carga de trabajo.

- MongoDB presentó ventajas importantes en Q1, que involucra expansión y agregación de arreglos anidados.
- PostgreSQL presentó ventajas en Q2, especialmente cuando se filtran y ordenan documentos mediante condiciones específicas.
- No existe evidencia para declarar un ganador global.

La selección debe basarse en las consultas predominantes, la estructura documental, los índices y los requisitos de consistencia de cada aplicación.

### 7.2 Diseñar índices según los filtros reales

Se recomienda evaluar índices compuestos que contemplen las condiciones de filtrado y ordenamiento de las consultas.

En MongoDB, Q2 utilizó el índice temporal, pero todavía recuperó documentos para evaluar el estado de pago y ordenar los resultados.

En PostgreSQL, conviene estudiar índices sobre expresiones JSONB y estrategias que reduzcan los escaneos completos cuando las consultas sean frecuentes.

La creación de índices debe validarse mediante nuevos planes de ejecución y pruebas controladas, ya que los índices también incrementan el almacenamiento y el costo de escritura.

### 7.3 Controlar la concurrencia

Las pruebas evidenciaron que aumentar la concurrencia no garantiza mayor throughput.

En varias condiciones, el incremento de concurrencia produjo latencias mucho mayores y throttling superior al 90%.

En despliegues cloud se recomienda:

- Definir límites de concurrencia por servicio.
- Aplicar control de carga y colas.
- Supervisar percentiles P95 y P99.
- Establecer límites de CPU y memoria adecuados.
- Evitar asignar concurrencia máxima sin evaluar la capacidad real del entorno.

### 7.4 Controlar memoria y operaciones de ordenamiento

PostgreSQL Q1 mostró un consumo elevado de memoria y operaciones de ordenamiento externo.

Se recomienda revisar la estructura de las consultas, el volumen de datos intermedios y la configuración de memoria por operación.

En MongoDB, debe evaluarse cuidadosamente el uso de `allowDiskUse` cuando las agregaciones puedan superar la memoria disponible.

### 7.5 Implementar observabilidad independiente

Se recomienda mantener métricas de:

- CPU utilizada.
- Memoria working set y RSS.
- Throttling de CPU.
- Eventos OOM.
- Operaciones por segundo.
- Percentiles de latencia.
- Lecturas y escrituras de disco.
- Derrames temporales.
- Errores y reconexiones.

Para futuras campañas, el ejecutor debería registrar explícitamente los instantes UTC de inicio y final de calentamiento y medición. Esto permitirá consultar Prometheus exclusivamente durante la ventana que corresponda a las operaciones medidas.

### 7.6 Mejorar la automatización experimental

Se recomienda completar la automatización de la matriz experimental y mantener separados los resultados de prueba y los resultados oficiales.

También es conveniente estandarizar los nombres de columnas del CSV de resultados para que correspondan directamente al esquema requerido por el proyecto.

## 8. Limitaciones del estudio

1. La campaña oficial quedó completada en 33 de las 36 ejecuciones previstas.
2. PostgreSQL Q1 con concurrencia 50 no produjo resultados válidos debido a terminaciones anormales de procesos internos del servidor. No se identificó una causa raíz concluyente.
3. Las métricas de Prometheus incluyen el calentamiento y la preparación de la ejecución, por lo que no representan exclusivamente los 300 segundos de medición.
4. La captura temporal de recursos no permite reconstruir con precisión los límites UTC de la medición de cada trabajador.
5. Los planes de ejecución son diagnósticos individuales y no deben confundirse con los promedios de las ejecuciones oficiales.
6. Los resultados corresponden a un único host y al perfil A; no deben generalizarse automáticamente a otros tamaños de infraestructura.
7. No se dispone de una métrica oficial de tiempo total de throttling ni de una columna de spill para todas las ejecuciones. El análisis de derrames se apoya en los planes de ejecución disponibles.

## 9. Conclusiones

El benchmark demuestra que MongoDB y PostgreSQL presentan comportamientos diferentes al procesar documentos JSON bajo límites controlados de CPU y memoria.

MongoDB obtuvo resultados superiores en Q1, donde se requiere expandir y agrupar elementos de arreglos anidados. PostgreSQL presentó mejores resultados en Q2, especialmente con concurrencia baja, donde su throughput fue aproximadamente tres veces superior al de MongoDB.

El incremento de concurrencia elevó las latencias y provocó throttling importante en distintas condiciones. Esto demuestra que la capacidad de procesamiento no depende únicamente del motor, sino también de la naturaleza de las consultas, los planes de ejecución, la memoria disponible y los límites del contenedor.

PostgreSQL Q1 mostró una combinación de latencias elevadas, consumo importante de memoria y ordenamientos externos. MongoDB Q1, por su parte, mostró una ventaja considerable de throughput en las condiciones que pudieron completarse.

La evidencia disponible permite concluir que no existe un motor ganador para todos los escenarios. La selección debe realizarse según el patrón de acceso, la complejidad de las consultas, la concurrencia prevista y los recursos disponibles.

A pesar de que una condición experimental no pudo completarse, las 33 ejecuciones válidas, las verificaciones funcionales y las evidencias de ejecución proporcionan una base suficiente para un análisis comparativo transparente. Las limitaciones identificadas deben considerarse al interpretar los resultados y al diseñar futuras campañas.

---

## 10. Evidencias y artefactos del proyecto

Los principales artefactos se encuentran organizados en el repositorio:

- `docker-compose.yml`: definición del entorno Docker.
- `config/benchmark.json`: configuración experimental.
- `scripts/benchmark_runner_formal.py`: ejecutor de la campaña formal.
- `scripts/synthetic_data_generator.py`: generador del dataset.
- `scripts/import_postgresql.py`: importación a PostgreSQL.
- `queries/mongodb/`: consultas de MongoDB.
- `queries/postgresql/`: consultas SQL.
- `results/raw/`: dataset y resultados originales.
- `results/raw/formal/`: resultados oficiales, latencias y métricas.
- `evidence/`: evidencias de entorno, importación, verificación y planes de ejecución.

**Observación sobre entregables:** el generador se encuentra dentro de `scripts/`, no en la raíz del repositorio. En la revisión realizada no se encontró `run_benchmarks.sh`; existe `scripts/aplicar_perfil.ps1`, que permite seleccionar y aplicar perfiles, pero no sustituye la automatización completa de la matriz experimental. El CSV formal conserva nombres de columnas propios del ejecutor y requiere una transformación documentada si se necesita ajustarlo al esquema nominal solicitado.

**Fin del informe técnico.**
## Compatibilidad del esquema CSV

Se conserva el CSV oficial original en `results/raw/formal/benchmark_results.csv`.
Adicionalmente, se generó `report/benchmark_results_compatible.csv` como archivo derivado
para facilitar la interoperabilidad con el esquema de salida solicitado.

El archivo derivado contiene 33 registros correspondientes a ejecuciones oficiales
válidas y 14 columnas. La columna `timestamp_epoch` se obtiene de `start_utc`,
expresada como segundos Unix UTC. Los campos `query` y `repetition` se renombran
como `query_id` y `run_number`, respectivamente. Las latencias se conservan en
milisegundos.

Las columnas `cpu_throttled_seconds`, `max_rss_mb` y `disk_spill` se mantienen
vacías porque el experimento no registró esas métricas con las definiciones
solicitadas. No se sustituyen por métricas aproximadas ni por valores cero.

El archivo compatible no reemplaza ni modifica los resultados originales.
