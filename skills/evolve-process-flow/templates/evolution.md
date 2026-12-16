# Evolutivo: <nombre>

- Tarea: <enlace a la nota de la tarea>
- Análisis de partida: [Análisis - <proceso>](Análisis%20-%20<proceso>.md)
- Fecha: <YYYY-MM-DD>
- Proyectos y rama de trabajo: <proyecto> (`<rama>`), <proyecto> (`<rama>`)

## Alcance del evolutivo

**Estado:** Provisional.

<!-- One row per component that requires a change. Adapt the columns when useful (for example, Red e infraestructura).
     For multiple points in a cell, use "- " for each point and separate them with <br>; keep the Markdown row on one source line.
     Use "Sin cambios" for a confirmed absence of changes and "Por confirmar" for unknowns.
     List important components reused unchanged and exclusions below the table when useful. -->

| Componente | Código | Configuración | BD y consultas |
|---|---|---|---|
| API de ejemplo | - Añadir un endpoint.<br>- Validar los datos recibidos. | Sin cambios. | - Añadir una columna a la tabla del componente.<br>- Actualizar la consulta de lectura. |

## Resumen del proceso

<!-- Paragraph 1: what the evolutivo wants to achieve and why. -->

<!-- Paragraph 2: how the process will be after the change and what takes part in it, including what is new. -->

<!-- One row per sequence, in the order of the cycle. The link text carries the title's suffix once the sequence is decided.
     States: Pendiente, En debate, Por aclarar, Decidido. -->

| Secuencia | Descripción | Descripción evolucionada | Estado |
|---|---|---|---|
| [<nombre corto>](#<Título%20de%20la%20sección>) | <la del análisis> | <cómo funcionará, resumido> | Pendiente |

## Ciclo del proceso

<!-- One section per sequence, in the same order as the analysis, with its original title.
     Suffix once decided: (sin afectar), (modificado), (reemplazado), (nuevo), (eliminado).
     Changed sections: introduction in its final state, then only the points that change, with their why.
     Paragraph marks: **Cambio:**, **Nuevo:**, **Se elimina:**. Code: final code, changed lines marked "# nuevo" / "# cambio". -->

### <Título original de la secuencia> (modificado)

- **Entorno**: <…>
- **Proyectos**: <…>

**Cambio:** <…>

### <Título original de la secuencia> (sin afectar)

<Una o dos frases de lo que hace.> Ver [<título>](Análisis%20-%20<proceso>.md#<Título%20de%20la%20sección>).

## Procesos periféricos

<!-- Only the processes that can really be affected. Verdicts: Afectado, A estudiar, Descartado (with the reason). -->

| Proceso | Dónde | Por qué puede verse afectado | Veredicto |
|---|---|---|---|
| <proceso> | `<ruta>` | <qué usa y cómo le afecta el cambio> | Afectado → [sección](#<Título%20de%20la%20sección>) |

### <Proceso periférico> (modificado)

<!-- Same structure as a section of the cycle. -->

## Pasos para aplicar el evolutivo

<!-- Ordered checklist, written in phase D. Who: Copilot, Tú or Juntos (Claude if written from Claude Code). ⏸ marks a sync point where the assistant waits for the user.
     Check steps note what was tested and the result once done. -->

1. [ ] **Copilot** · <proyecto> · <qué> → [<sección>](#<Título%20de%20la%20sección>)
2. [ ] **Tú** · <bd o sistema> (<entorno>) · <qué> → registro [C1](Registro%20de%20cambios%20-%20<nombre>.md#C1%20·%20<cambio>) ⏸
3. [ ] **Juntos** · <entorno> · <comprobación>
