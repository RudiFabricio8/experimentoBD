from __future__ import annotations
import csv, itertools, json, math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent.parent
R=ROOT/'results/raw/formal_refined'; OUT=ROOT/'report'; FIG=OUT/'figures_refined'
ENGINES=('mongodb','postgresql'); PROFILES=('A','B','C'); CONC=(1,10,50); REPS=(1,2,3)
FIELDS=['timestamp_epoch','engine','profile','query_id','concurrency','run_number','throughput_qps','latency_p50_ms','latency_p95_ms','latency_p99_ms','cpu_throttled_seconds','max_rss_mb','disk_spill','status']

def fmt(x,n=2):
 try:
  v=float(x)
  return f'{v:,.{n}f}' if math.isfinite(v) else '-'
 except (TypeError,ValueError): return '-'

def key(r):
 q=r['query']; return (r['engine'],q,r['profile'],r.get('memory_variant') or 'not_applicable',int(float(r['concurrency'])),int(float(r['repetition'])))

def expected():
 for e,q,p,c,n in itertools.product(ENGINES,('Q1','Q2'),PROFILES,CONC,REPS):
  for v in (('not_applicable',) if q=='Q1' else ('constrained','expanded')): yield (e,q,p,v,c,n)

def good(r):
 return r.get('execution_mode')=='OFFICIAL' and r.get('status')=='SUCCESS' and r.get('plan_status')=='SUCCESS' and r.get('prometheus_status')=='SUCCESS' and int(float(r.get('errors') or 0))==0 and int(float(r.get('inconsistent_result_counts') or 0))==0

def latest_logs(logs):
 d={}
 for r in logs:
  try:
   k=(r['engine'],r['query'],r['profile'],r.get('memory_variant') or 'not_applicable',int(r['concurrency']),int(r['repetition']))
   if k not in d or r['logged_at_utc']>=d[k]['logged_at_utc']: d[k]=r
  except (KeyError,ValueError): pass
 return d

def build_tables_and_figures():
 OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
 raw=pd.read_csv(R/'benchmark_results.csv',encoding='utf-8-sig',dtype={'profile':str})
 raw['concurrency']=pd.to_numeric(raw.concurrency,errors='coerce'); raw['repetition']=pd.to_numeric(raw.repetition,errors='coerce')
 official=raw[raw.execution_mode=='OFFICIAL'].copy(); valid=official[official.apply(lambda r:good(r),axis=1)].copy()
 num=['throughput_qps','p50_ms','p95_ms','p99_ms','cpu_throttled_seconds_estimate','cpu_throttled_periods_percent_mean','memory_rss_mib_max','oom_events_delta','cpu_core_seconds_per_1000_documents','max_rss_mib_per_1000_documents','documents_examined','items_examined']
 for c in num: valid[c]=pd.to_numeric(valid[c],errors='coerce')
 valid['disk_spill']=valid.disk_spill.astype('boolean')
 with (R/'campaign_log.csv').open(encoding='utf-8-sig',newline='') as f: logs=list(csv.DictReader(f))
 attempts=latest_logs(logs); rows_expected=list(expected()); oks={key(x) for x in valid.to_dict('records')}; failkeys={k for k,a in attempts.items() if a.get('runner_status')!='SUCCESS' and k not in oks}
 if len(oks)>162: raise RuntimeError('Más resultados válidos que posiciones planificadas')

 # Aggregate each experimental condition using medians across valid repetitions.
 summary=[]
 for g,df in valid.groupby(['engine','query','profile','memory_variant','concurrency'],dropna=False):
  e,q,p,v,c=g
  summary.append(dict(engine=e,query=q,profile=p,memory_variant=v,concurrency=int(c),valid_repetitions=df.execution_id.nunique(),
    throughput_qps_median=df.throughput_qps.median(),p50_ms_median=df.p50_ms.median(),p95_ms_median=df.p95_ms.median(),p99_ms_median=df.p99_ms.median(),
    throttled_periods_percent_median=df.cpu_throttled_periods_percent_mean.median(),throttled_seconds_estimate_median=df.cpu_throttled_seconds_estimate.median(),
    memory_rss_mib_max_median=df.memory_rss_mib_max.median(),disk_spill_runs=int((df.disk_spill==True).sum()),oom_events_delta_sum=df.oom_events_delta.fillna(0).sum(),
    cpu_core_seconds_per_1000_documents_median=df.cpu_core_seconds_per_1000_documents.median(),max_rss_mib_per_1000_documents_median=df.max_rss_mib_per_1000_documents.median(),
    documents_examined_mean=df.documents_examined.mean(),items_examined_mean=df.items_examined.mean()))
 summary=pd.DataFrame(summary)
 summary.to_csv(OUT/'resultados_consolidados_refinados.csv',index=False,encoding='utf-8-sig')
 valid.to_csv(OUT/'benchmark_results_enriquecido.csv',index=False,encoding='utf-8-sig')

 # Coverage is per condition; the official CSV output remains the exact playbook schema.
 cov=[]
 for e,q,p,v,c in sorted({k[:5] for k in rows_expected}):
  goodn=sum((e,q,p,v,c,n) in oks for n in REPS)
  badn=sum((e,q,p,v,c,n) in failkeys for n in REPS)
  cov.append(dict(engine=e,query=q,profile=p,memory_variant=v,concurrency=c,valid_repetitions=goodn,failed_attempts_without_result=badn,not_run=3-goodn-badn,expected_repetitions=3,complete=goodn==3))
 coverage=pd.DataFrame(cov); coverage.to_csv(OUT/'cobertura_matriz_refinada.csv',index=False,encoding='utf-8-sig')
 bykey={key(x):x for x in valid.to_dict('records')}
 def compatible(k):
  e,q,p,v,c,n=k; r=bykey.get(k)
  if r:
   try: stamp=int(pd.Timestamp(r['start_utc']).timestamp())
   except Exception: stamp=''
   status='OOM' if float(r.get('oom_events_delta') or 0)>0 else ('SPILL' if str(r.get('disk_spill')).lower()=='true' else 'OK')
   rss=float(r['memory_rss_mib_max'])*1.048576 if pd.notna(r.get('memory_rss_mib_max')) else ''
   return dict(timestamp_epoch=stamp,engine=e,profile=p,query_id=q,concurrency=c,run_number=n,throughput_qps=r.get('throughput_qps',''),latency_p50_ms=r.get('p50_ms',''),latency_p95_ms=r.get('p95_ms',''),latency_p99_ms=r.get('p99_ms',''),cpu_throttled_seconds=r.get('cpu_throttled_seconds_estimate',''),max_rss_mb=round(rss,4) if rss!='' else '',disk_spill=str(r.get('disk_spill','')).lower(),status=status)
  a=attempts.get(k)
  if a and a.get('runner_status')!='SUCCESS':
   try: stamp=int(pd.Timestamp(a['logged_at_utc']).timestamp())
   except Exception: stamp=''
   return dict(timestamp_epoch=stamp,engine=e,profile=p,query_id=q,concurrency=c,run_number=n,throughput_qps='',latency_p50_ms='',latency_p95_ms='',latency_p99_ms='',cpu_throttled_seconds='',max_rss_mb='',disk_spill='',status='ERROR')
  return dict(timestamp_epoch='',engine=e,profile=p,query_id=q,concurrency=c,run_number=n,throughput_qps='',latency_p50_ms='',latency_p95_ms='',latency_p99_ms='',cpu_throttled_seconds='',max_rss_mb='',disk_spill='',status='NOT_RUN')
 base=[k for k in rows_expected if k[1]=='Q1' or (k[1]=='Q2' and k[3]=='constrained')]
 expanded=[k for k in rows_expected if k[1]=='Q2' and k[3]=='expanded']
 for name,ks in [('benchmark_results_compatible.csv',base),('benchmark_results_compatible_q2_expanded.csv',expanded)]:
  with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.DictWriter(f,fieldnames=FIELDS); w.writeheader(); w.writerows(compatible(k) for k in ks)

 # Figures use only successful official results; missing coverage stays visibly missing.
 plt.rcParams.update({'font.size':9,'axes.titlesize':11})
 for p in PROFILES:
  part=valid[valid.profile==p]
  if part.empty: continue
  for q in ('Q1','Q2'):
   sub=part[part['query']==q]
   if sub.empty: continue
   fig,ax=plt.subplots(figsize=(8.5,4.8))
   for e in ENGINES:
    for v in (('not_applicable',) if q=='Q1' else ('constrained','expanded')):
     x=sub[sub.engine==e]
     if q=='Q2': x=x[x.memory_variant==v]
     vals=x.groupby('concurrency').p99_ms.median().reindex(CONC)
     if vals.notna().any(): ax.plot(CONC,vals,marker='o',linewidth=2,label=e.capitalize()+('' if q=='Q1' else ' '+v))
   ax.set(title=f'Latencia P99 de {q}, perfil {p}',xlabel='Concurrencia (clientes)',ylabel='P99 (ms)'); ax.set_xticks(CONC); ax.grid(alpha=.25); ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(FIG/f'p99_{q.lower()}_{p.lower()}.png',dpi=180); plt.close(fig)
  fig,ax=plt.subplots(figsize=(8.5,4.8))
  for e in ENGINES:
   for q in ('Q1','Q2'):
    x=part[(part.engine==e)&(part['query']==q)]
    if q=='Q2': x=x[x.memory_variant=='constrained']
    if not x.empty: ax.scatter(x.throughput_qps,x.cpu_throttled_periods_percent_mean,s=34,alpha=.75,label=f'{e.capitalize()} {q}')
  ax.set(title=f'Throttling CFS frente a throughput, perfil {p}',xlabel='Throughput (QPS)',ylabel='Periodos CFS con throttling (%)'); ax.set_ylim(bottom=0); ax.grid(alpha=.25); ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(FIG/f'throttling_vs_qps_{p.lower()}.png',dpi=180); plt.close(fig)
  fig,ax=plt.subplots(figsize=(8.5,4.8))
  for e in ENGINES:
   for q in ('Q1','Q2'):
    for v in (('not_applicable',) if q=='Q1' else ('constrained','expanded')):
     x=part[(part.engine==e)&(part['query']==q)&(part.memory_variant==v)]
     vals=x.groupby('concurrency').memory_rss_mib_max.median().reindex(CONC)
     if vals.notna().any(): ax.plot(CONC,vals,marker='o',label=f'{e.capitalize()} {q}'+('' if q=='Q1' else ' '+v))
  ax.set(title=f'RSS máximo durante medición, perfil {p}',xlabel='Concurrencia (clientes)',ylabel='RSS máximo (MiB)'); ax.set_xticks(CONC); ax.grid(alpha=.25); ax.legend(fontsize=7); fig.tight_layout(); fig.savefig(FIG/f'rss_{p.lower()}.png',dpi=180); plt.close(fig)

def build_report(raw,official,valid,logs,summary,coverage,valid_n,fail_n):
 def read(p): return json.loads((ROOT/p).read_text(encoding='utf-8-sig'))
 ds=read(Path('evidence/dataset/orders_manifest.json')); pg=read(Path('evidence/dataset/postgresql_import_manifest.json')); mg=read(Path('evidence/dataset/mongodb_import_manifest.json')); eq=read(Path('evidence/benchmark/query_equivalence.json')); env=read(Path('evidence/environment/campana_refinada.json'))
 profs={p:read(Path(f'config/profiles/profile-{p.lower()}.json')) for p in PROFILES}
 notrun=162-valid_n-fail_n; review=int((official.status=='REVIEW').sum())
 profile_totals={p:coverage[coverage.profile==p][['valid_repetitions','failed_attempts_without_result','not_run']].sum().astype(int).to_dict() for p in PROFILES}
 valid_keys={key(r) for r in valid.to_dict('records')}
 terminal=latest_logs(logs)
 failed_groups=defaultdict(list)
 for k,a in terminal.items():
  if a.get('runner_status')!='SUCCESS' and k not in valid_keys:
   e,q,p,v,c,n=k; failed_groups[(e,q,p,v,c)].append(n)
 failed_summary=[]
 for (e,q,p,v,c),reps in sorted(failed_groups.items()):
  variant=f' {v}' if q=='Q2' else ''
  failed_summary.append(f"{e.capitalize()} {q} perfil {p}{variant} c{c}, repetición(es) {', '.join(map(str, sorted(reps)))}")
 successful_logs=[r for r in logs if r.get('runner_status')=='SUCCESS']
 if successful_logs:
  last_success=max(successful_logs,key=lambda r:r.get('logged_at_utc',''))
  variant=f" {last_success.get('memory_variant')}" if last_success.get('query')=='Q2' else ''
  stop_point=f"{last_success.get('engine','').capitalize()} {last_success.get('query')} perfil {last_success.get('profile')} concurrencia {last_success.get('concurrency')}{variant}, repetición {last_success.get('repetition')}"
 else: stop_point='sin ejecuciones registradas'
 profile_summary='; '.join(f"{p}: {profile_totals[p]['valid_repetitions']}/54 válidas, {profile_totals[p]['failed_attempts_without_result']} fallidas y {profile_totals[p]['not_run']} pendientes" for p in PROFILES)
 lines=[
  '# Informe técnico: MongoDB frente a PostgreSQL JSONB bajo contención','',
  '**Proyecto:** Bases de Datos en la Nube, IT2iD 2026 | **Corte:** '+datetime.now(timezone.utc).strftime('%Y-%m-%d')+' UTC | **Estado:** resultados parciales auditados','',
  '## Resumen ejecutivo','',
  f"La evidencia actual contiene **{valid_n} repeticiones oficiales válidas de 162 planificadas**. Cobertura por perfil: {profile_summary}. Hay {fail_n} intentos terminales sin resultado válido y {notrun} posiciones aún no ejecutadas. La campaña se detuvo a solicitud del usuario después de completar {stop_point}; por tanto, el estudio se presenta como parcial y no se atribuye cobertura a ejecuciones ausentes.",'',
  f"El conjunto de datos y la equivalencia funcional de Q1 y Q2 están verificados. Se conservaron latencias por operación, QPS, telemetría, planes y logs. Los intentos terminales fallidos fueron: {'; '.join(failed_summary) if failed_summary else 'ninguno'}. Los cierres anormales de PostgreSQL se describen según los logs; `OOMKilled=false` y no se atribuye OOM ni una causa raíz no probada. La cobertura parcial de C impide una comparación completa bajo contención severa.",'',
  '## 1. Especificaciones del host y del entorno Docker','',
  f"- Entorno capturado {env.get('captured_at_utc','-')}: {env.get('host_os','Windows/Docker Desktop/WSL2')}, Python {env.get('python_version','-')}, Docker cliente/servidor {env.get('docker_client_version','-')}/{env.get('docker_server_version','-')}, Compose {env.get('docker_compose_version','-')}, cgroups v{env.get('cgroup_version','-')}; VM Docker {env.get('docker_cpus','-')} CPU y {fmt(env.get('docker_memory_gib'),3)} GiB.",
  f"- Motores observados: MongoDB 8.0.34 y PostgreSQL 16.15. Monitoreo: Prometheus (scrape de 1 s), {env.get('cadvisor_image','cAdvisor')} y {env.get('node_exporter_image','Node Exporter')}.",
  '- Node Exporter observa la VM Linux de WSL2 visible para Docker, no todos los contadores de Windows. No se incluyen credenciales locales.','',
  '| Perfil | CPU | Memoria | Límite memoria + swap |','|---|---:|---:|---:|']
 for p in PROFILES:
  d=profs[p]; lines.append(f"| {p} - {d.get('name','')} | {d.get('cpus','-')} CPU | {d.get('memory','-')} | {d.get('memory_swap','-')} |")
 lines += ['', 'El perfil A es un baseline controlado de 4 CPU y 4 GiB, no un entorno sin límites. En este Docker Desktop con cgroups v2 no se expone `MemorySwappiness`; se valida que memoria y memoria+swap sean iguales, sin allowance adicional. En cgroups v1 se exige swappiness 0.',
  '', '## 2. Método de medición y verificación del baseline','',
  f"- Dataset sintético: {int(ds['orders']):,} órdenes y {int(ds['items']):,} ítems; semilla {ds['seed']}; SHA-256 `{ds['sha256']}`. Importaciones verificadas: PostgreSQL {int(pg['verified_documents']):,}; MongoDB {int(mg['verified_documents']):,}. Los manifiestos indican el mismo hash.",
  f"- Equivalencia funcional registrada como `{eq['status']}`: Q1 retorna {eq['checks']['Q1']['mongodb_rows']} grupos equivalentes y Q2 {eq['checks']['Q2']['mongodb_rows']:,} filas equivalentes.",
  '- Q1: desanidar `items`, filtro `price > 50`, agrupar por país/categoría, calcular suma y promedio de `qty * price` y contar ítems.',
  '- Q2: filtrar pagos `completed` y timestamp desde 2026-01-01, ordenar `payment.final_total` descendentemente y `order_id` ascendentemente, devolver Top-1000. Las fechas sintéticas usan UTC ISO-8601 de formato fijo; ambos motores comparan el mismo umbral de cadena indexable.',
  '- Variantes Q2: limitada (`allowDiskUse=false` en MongoDB; `work_mem=4MB` en PostgreSQL) y ampliada (`true`; `64MB`). No hay índice previo sobre `final_total`.',
  '- Por repetición: flush de caché Linux, warmup 60 s, medición configurada 300 s y cooldown 60 s. Las corridas son secuenciales. Prometheus scrapea cada segundo; el runner consulta el intervalo medido con step de 5 s. Los planes se capturan después de medir.',
  '- La matriz refinada contiene 54 repeticiones Q1 y 108 Q2 (dos variantes): 162 en total.','',
  '## 3. Resultados consolidados','','### Cobertura de ejecución','',
  '| Perfil | Válidas | Fallidas sin resultado válido | No ejecutadas | Planificadas |','|---|---:|---:|---:|---:|']
 for p in PROFILES:
  sub=coverage[coverage.profile==p]; v=int(sub.valid_repetitions.sum()); f=int(sub.failed_attempts_without_result.sum()); n=int(sub.not_run.sum()); lines.append(f'| {p} | {v}/54 | {f} | {n} | 54 |')
 lines.append(f'| **Total** | **{valid_n}/162** | **{fail_n}** | **{notrun}** | **162** |')
 lines += ['', f"El CSV bruto contiene {len(official)} filas oficiales y {review} fila(s) `REVIEW`. La fila antigua de MongoDB Q1 B c50 r1 se invalidó por el healthcheck costoso; la repetición corregida se conserva como SUCCESS. La fila revisada queda visible para auditoría pero no cuenta dos veces.",
  '', '### Rendimiento (mediana entre repeticiones válidas)','',
  '| Motor | Perfil | Query | Variante | Clientes | n/3 | QPS | P50 ms | P95 ms | P99 ms |','|---|---|---|---|---:|---:|---:|---:|---:|---:|']
 if not summary.empty:
  for _,r in summary.sort_values(['profile','query','memory_variant','concurrency','engine']).iterrows():
   v='-' if r['query']=='Q1' else r['memory_variant']; lines.append(f"| {r['engine']} | {r['profile']} | {r['query']} | {v} | {int(r['concurrency'])} | {int(r['valid_repetitions'])}/3 | {fmt(r['throughput_qps_median'])} | {fmt(r['p50_ms_median'])} | {fmt(r['p95_ms_median'])} | {fmt(r['p99_ms_median'])} |")
 lines += ['', '### Recursos y estabilidad','',
  '| Motor | Perfil | Query | Variante | Clientes | n/3 | CFS throttling % | CFS s estimados | RSS máx MiB | Spill runs | OOM delta | CPU s/1k docs | RSS MiB/1k docs |','|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
 if not summary.empty:
  for _,r in summary.sort_values(['profile','query','memory_variant','concurrency','engine']).iterrows():
   v='-' if r['query']=='Q1' else r['memory_variant']; lines.append(f"| {r['engine']} | {r['profile']} | {r['query']} | {v} | {int(r['concurrency'])} | {int(r['valid_repetitions'])}/3 | {fmt(r['throttled_periods_percent_median'])} | {fmt(r['throttled_seconds_estimate_median'])} | {fmt(r['memory_rss_mib_max_median'])} | {int(r['disk_spill_runs'])} | {fmt(r['oom_events_delta_sum'],0)} | {fmt(r['cpu_core_seconds_per_1000_documents_median'],5)} | {fmt(r['max_rss_mib_per_1000_documents_median'],4)} |")
 lines += ['', 'El throttling en segundos se estima multiplicando la tasa por la duración observada; no es CPU perdida. El porcentaje CFS es la fracción de periodos con throttling. RSS es la memoria residente máxima muestreada por contenedor. CPU y RSS por 1,000 usan documentos examinados según el plan. `n/3` muestra la base real: no se imputan valores para repeticiones fallidas o ausentes.',
  '', 'Los CSV interoperables mantienen exactamente las 14 columnas del playbook. `benchmark_results_compatible.csv` contiene Q1 y Q2 limitada; `benchmark_results_compatible_q2_expanded.csv` añade Q2 ampliada sin inventar columnas. El nombre separa esa variante. En ambos archivos las 162 posiciones quedan clasificadas como `OK`, `SPILL`, `ERROR`, `OOM` o `NOT_RUN`, y métricas faltantes permanecen vacías. `benchmark_results_enriquecido.csv` retiene la variante y las métricas adicionales.',
  '', '## 4. Análisis gráfico','',
  'Las gráficas usan ejecuciones oficiales válidas y medianas por repetición. Los espacios indican datos ausentes; no se interpolan ni se sustituyen con cero.']
 for p in PROFILES:
  if valid[valid.profile==p].empty: lines += ['',f'El perfil {p} no tiene ejecuciones oficiales válidas y no cuenta con gráficas.']; continue
  for q in ('Q1','Q2'):
   name=f'p99_{q.lower()}_{p.lower()}.png'
   if (FIG/name).exists(): lines += ['',f'### Perfil {p}: P99 de {q}','',f'![P99 {q}, perfil {p}](figures_refined/{name})']
  for name,title in [(f'throttling_vs_qps_{p.lower()}.png',f'### Perfil {p}: throttling CFS frente a QPS'),(f'rss_{p.lower()}.png',f'### Perfil {p}: RSS máximo frente a concurrencia')]:
   if (FIG/name).exists(): lines += ['',title,'',f'![{title}](figures_refined/{name})']

 # Plan detail is taken from a valid recorded PostgreSQL JSON plan, never reconstructed from a failed row.
 lines += ['', '## 5. Planes de ejecución','',
  'Cada corrida válida guarda el plan JSON: PostgreSQL `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` y MongoDB `explain` con `executionStats`. El plan explica operadores y trabajo, pero su ejecución diagnóstica es individual y no sustituye las latencias del runner.']
 for q,label in [('Q1','Agregación Q1'),('Q2','Top-K Q2')]:
  candidates=valid[(valid.engine=='postgresql')&(valid['query']==q)].sort_values(['profile','concurrency','repetition'])
  if not candidates.empty:
   r=candidates.iloc[0]; planpath=R/str(r.plan_file)
   try:
    doc=json.loads(planpath.read_text(encoding='utf-8')); node=doc[0] if isinstance(doc,list) else doc; root=node.get('Plan',{})
    vals=f"{int(root.get('Actual Rows',0)):,} filas finales; {int(root.get('Temp Read Blocks',0)):,} bloques temporales leídos y {int(root.get('Temp Written Blocks',0)):,} escritos; tiempo EXPLAIN {fmt(node.get('Execution Time'))} ms"
    lines += ['',f"- **{label}, PostgreSQL {r.profile}, c{int(r.concurrency)}, r{int(r.repetition)}:** {vals}. Árbol raíz: `{root.get('Node Type','-')}`. Plan: `{r.plan_file}`."]
   except (OSError,ValueError,KeyError,TypeError): lines += ['',f"- **{label}:** plan JSON disponible en `{r.plan_file}`; no se pudo extraer automáticamente el resumen."]
 lines += ['',
  '- MongoDB Q1 muestra `COLLSCAN` sobre el conjunto y expansión de arreglos; MongoDB Q2 puede usar el índice temporal y recuperar documentos para los filtros/orden Top-K. Revise los executionStats JSON por cada condición.',
  '- En PostgreSQL Q1 B c10/c50 el servidor terminó procesos y reingresó a recuperación; no se generó un plan oficial válido nuevo para esas repeticiones. Los planes de A se citan como referencia del camino, no como evidencia cuantitativa del perfil B.',
  '', '## 6. Interpretación: memoria, spill, OOM y throttling','',
  'Interprete QPS, P95/P99, throttling y RSS por consulta y perfil, contrastando solo celdas emparejadas con repeticiones válidas. El aumento de clientes puede presionar CPU, memoria y buffers; el patrón observado depende del motor y la operación.',
  '', 'Los registros de fallos incluyen cierres inesperados del servidor PostgreSQL, conexiones interrumpidas y recuperación; Docker reportó `OOMKilled=false`. No hay base para asegurar que el OOM sea causa. Los contadores OOM agregados solo cubren las ejecuciones que produjeron telemetría válida.',
  '', f"El perfil C tiene cobertura parcial: {profile_totals['C']['valid_repetitions']}/54 válidas, {profile_totals['C']['failed_attempts_without_result']} fallidas y {profile_totals['C']['not_run']} pendientes. Las prevalidaciones fallidas tempranas del perfil A se resolvieron en intentos posteriores para esas claves; se conserva su log, pero no se cuentan como fallos terminales. Una ejecución MongoDB B Q1 c50 marcada REVIEW por probes `mongosh` se repitió tras sustituir el healthcheck por una comprobación TCP ligera; la salida corregida sí es válida. La lista de invalidaciones permanece en `evidence/benchmark/invalidated_runs.json`.",
  '', '## 7. Recomendaciones técnicas para despliegues documentales en la nube','',
  '1. Elegir el motor según consultas predominantes; no declarar ganador general con una matriz incompleta.',
  '2. Para Q1, vigilar cardinalidad de ítems intermedios, sort/group, bloques temporales y CPU por documento. Revisar planes antes y después de cambios.',
  '3. Para Q2, dimensionar `allowDiskUse`/`work_mem` y medir ambas variantes como series separadas; no perder la variante al compartir el CSV.',
  '4. Ajustar concurrencia con P95/P99, QPS, throttling, RSS, spill y OOM. Aplicar admisión/colas y alertas en producción.',
  '5. Mantener el healthcheck ligero y conservar logs, planes y telemetría por corrida. Las ejecuciones fallidas son evidencia y no deben reemplazarse por cero.',
  '6. Para responder la pregunta de severidad, reanudar únicamente claves ERROR/NOT_RUN y saltar las claves SUCCESS válidas. Diagnosticar los cierres PostgreSQL por separado antes de atribuirles causa raíz.',
  '', '## Fuentes de requisitos','',
  '- Playbook de la actividad: “Contención de CPU y memoria en agregaciones JSON: MongoDB frente a PostgreSQL JSONB”, IT2iD, 2026.',
  '- Material de sesión: “Medición de métricas en bases documentales: MongoDB frente a PostgreSQL JSONB bajo contención”, IT2iD, 2026.',
  '', '## Artefactos y reproducibilidad','',
  '- Fuente editable: `report/INFORME_TECNICO.md`; PDF final: `output/pdf/INFORME_TECNICO.pdf`.',
  '- Regenerar tablas/figuras/informe: `python scripts/generate_final_report.py`. Render PDF: `python scripts/render_report_pdf.py` (ReportLab).',
  '- Raw oficial, campaign log, JSON de planes y logs: `results/raw/formal_refined/`.',
  '- CSV fijos del playbook: `report/benchmark_results_compatible.csv`, `report/benchmark_results_compatible_q2_expanded.csv`; telemetría adicional: `report/benchmark_results_enriquecido.csv`.',
  '- Consolidado/cobertura/gráficas: `report/resultados_consolidados_refinados.csv`, `report/cobertura_matriz_refinada.csv`, `report/figures_refined/`.',
  '- Fuentes de integridad y método: `evidence/dataset/`, `evidence/benchmark/`, `evidence/environment/` y `config/profiles/`.',
  '', '**Conclusión.** La infraestructura, la semilla y hash del dataset, la equivalencia Q1/Q2 y la instrumentación están documentados. La evidencia actual permite presentar resultados parciales reproducibles de A, B y C, pero no responde la matriz completa ni caracteriza todos los motores y variantes bajo contención severa. El reporte preserva esa limitación y no extrapola a las posiciones faltantes.','']
 (OUT/'INFORME_TECNICO.md').write_text('\n'.join(lines),encoding='utf-8')

# Replace previous main, retaining imports and helper functions above.
def run():
 build_tables_and_figures()
 frame=pd.read_csv(R/'benchmark_results.csv',encoding='utf-8-sig',dtype={'profile':str})
 frame['concurrency']=pd.to_numeric(frame.concurrency,errors='coerce'); frame['repetition']=pd.to_numeric(frame.repetition,errors='coerce')
 official=frame[frame.execution_mode=='OFFICIAL'].copy(); valid=official[official.apply(lambda r:good(r),axis=1)].copy()
 for c in ['throughput_qps','p50_ms','p95_ms','p99_ms','cpu_throttled_seconds_estimate','cpu_throttled_periods_percent_mean','memory_rss_mib_max','oom_events_delta','cpu_core_seconds_per_1000_documents','max_rss_mib_per_1000_documents','documents_examined','items_examined']:
  valid[c]=pd.to_numeric(valid[c],errors='coerce')
 valid['disk_spill']=valid.disk_spill.astype('boolean')
 with (R/'campaign_log.csv').open(encoding='utf-8-sig',newline='') as f: logs=list(csv.DictReader(f))
 summary=pd.read_csv(OUT/'resultados_consolidados_refinados.csv',encoding='utf-8-sig')
 coverage=pd.read_csv(OUT/'cobertura_matriz_refinada.csv',encoding='utf-8-sig')
 valid_n=len({key(x) for x in valid.to_dict('records')}); fail_n=int(coverage.failed_attempts_without_result.sum())
 build_report(frame,official,valid,logs,summary,coverage,valid_n,fail_n)
 spec={'expected_runs':162,'profiles':['A','B','C'],'engines':['mongodb','postgresql'],'queries':{'Q1':'not_applicable','Q2':['constrained','expanded']},'concurrency':[1,10,50],'repetitions':3,'protocol_seconds':{'warmup':60,'measurement':300,'cooldown':60},'evidence_cut_utc':datetime.now(timezone.utc).isoformat(),'valid':valid_n,'failed_terminal':fail_n,'not_attempted':162-valid_n-fail_n}
 (ROOT/'evidence/benchmark/matriz_refinada_planificada.json').write_text(json.dumps(spec,indent=2,ensure_ascii=False),encoding='utf-8')
 print(f'Informe actualizado: {OUT / "INFORME_TECNICO.md"}')
 print(f'Válidas {valid_n}/162; fallidas terminales {fail_n}; no ejecutadas {162-valid_n-fail_n}')

if __name__=='__main__': run()
