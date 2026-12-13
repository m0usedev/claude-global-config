# Writing rules for analysis documents

These rules are shared: analyze-process-flow writes analyses with them, and evolve-process-flow writes the evolutivo sections with them (with the differences its skill lists). The fixed labels of the document (`Resumen del proceso`, `Ciclo del proceso`, `Entorno`…) are in Spanish. Translate them if the document is written in another language. The examples are in Spanish because they show what the output looks like.

## Document structure

1. **Title and analysis data**: date, mode (`al uso` or `para el evolutivo <nombre>`), and each project with its branch and short commit. evolve-process-flow uses the commits to know whether the analysis is still current.
2. **Resumen del proceso**:
   - First paragraph: what the user wants to know and about what. In evolutivo mode, also the planned change.
   - Second paragraph: what the process consists of and what takes part: which front end, which back ends, which databases, which configuration, jobs or queues.
   - The sequence table, with the columns `Secuencia` and `Descripción`. Each name links to its section in the cycle and can be shorter than the section title. The description says, in one or two sentences, what happens, which decisions are taken and what comes out.
3. **Ciclo del proceso**: one `###` section per sequence, in the same order as the table.
4. **Puntos no verificados**: only if there are any. Each point says what could not be verified and what would be needed to verify it.

## Section introduction

Each section of the cycle starts with a short list that says where the section happens and which pieces take part. Only the fields the section needs: never fill a field just to have it.

- **Entorno**: where it happens. It is open: front, back, a database (SQL, MongoDB…), a scheduled job, a queue… whatever describes the place best.
- **Proyectos**: the projects involved, by name: each API's name if they are APIs, the web's name if it is a front end.
- **Bases de datos**: which ones and, for each, the tables or collections touched, grouped by the project that uses them.
- Other fields, only when they take part: **Páginas o módulos** (front end), **Llama a las APIs**, **Jobs**, **Colas/eventos**, **Configuración** (file and keys).

```markdown
- **Entorno**: back
- **Proyectos**: API contratos, API clientes
- **Bases de datos**:
  - API contratos: `contratos_bd` → tablas `cliente`, `contrato`, `alta`
  - API clientes: `bancos_bd` → tabla `cuentas_bancarias`
```

```markdown
- **Entorno**: front
- **Proyectos**: portal de agentes
- **Páginas o módulos**: alta de contrato
- **Llama a las APIs**: contratos, validaciones
```

```markdown
- **Entorno**: job programado (diario)
- **Proyectos**: job de facturación
- **Bases de datos**:
  - Job de facturación: MongoDB `facturas` → colección `pendientes`
```

## Rules

1. **Order**: the sequences go in the order they happen, switching environments when the flow goes back and forth (front → back → front). The table and the sections follow the same order.

2. **Titles** describe what happens and are unique in the document, because links depend on them. Don't number them: an evolutivo inserts new sequences without renaming the others.

3. **Tell it as a tour**: "primero llegan estos datos, que manda el front en [Envío del alta](#…); con ellos se valida X; si sale bien se hace esto, si sale mal esto otro…".

4. **One paragraph per moment of the process**: each paragraph is a stretch of **consecutive** steps of the flow, told in the order they run, about 2 to 5 sentences long, separated from the next one by a blank line.
   - **Sequential order comes before everything else.** A paragraph only groups steps that come one after another in the code; never group by topic by reordering them. If the code gets the client's data, then computes something about the contract, then evaluates the client, tell it in that order: the client's data, the contract computation, the client evaluation. Don't merge "get and evaluate the client" and skip the contract step in between.
   - When a step uses data obtained earlier, say where it comes from ("con los datos del cliente que se obtuvieron al principio, …").
   - Start a new paragraph when the place changes (another project, another endpoint, entering a function), at a decision whose branches matter, and before a code block.
   - Join a trivial one-sentence step to the paragraph next to it. Split a paragraph that mixes two decisions.
   - When a decision has more than two branches, or each branch has several steps, put the branches in a short list inside the paragraph.
   - With code: the paragraph ends with the sentence that introduces the code ("la evaluación es esta:"), the block goes right below it, and the story goes on in the next paragraph ("Si no hay motivos de rechazo…").

<!--
DISCARDED ALTERNATIVE. NEVER APPLY IT. It is kept here only as a record, in case the user wants to bring it back some day:
"One paragraph per atomic step (receive, validate, decide, save, call, respond), each separated by a blank line."
-->

5. **Where we are**: when a section spans several projects, every step makes clear where it happens ("En la API de contratos se llama a…").

6. **Nesting (matryoshka) and locations**:
   - When you **enter a container** (an endpoint, a job, a queue consumer, a front-end page or component), give its location: `POST /contratos` (`src/controllers/contratos.py` → `crear_contrato`).
   - What is called inside a container already located, and explained in one sentence, **gets no location**: name it, say what it receives and what it returns. The reader finds it by opening the container.
   - When you have to **enter a function** to tell its steps, start a new paragraph with its location ("Ahora se llama a `calcular_tarifa` (`src/services/tarifas.py`) para…") and give its steps their own paragraphs. When it ends, come back explicitly: "De vuelta en `crear_contrato`, …".
   - Enter a function only if what it does inside affects a decision or a piece of data of the process. Helpers (formatting, logging, mapping) get one sentence.
   - Location format: the path relative to the project's root plus the symbol, with the project's name in front when the section spans several projects. No line numbers: they change with every commit.

7. **Links between sections**: whenever a section mentions something told in another section of the cycle, link to that section's title. Link in both directions: the caller links to what it calls, and what is called links back to the caller.
   - The front end calls a back-end API whose handling has its own section: "se llama a `POST /contratos`, que se explica en [Validación y guardado del contrato](#…)".
   - The back end receives data another sequence sends: "recibe el formulario que manda el portal en [Envío del alta](#…)".
   - The flow returns to an earlier or later point: "la respuesta vuelve al portal, que la trata en [Resultado del alta en el portal](#…)".
   - Link style: standard Markdown links, never `[[wikilinks]]`, the same rule as in every system of the user's notes. Spaces and parentheses are encoded (`%20`, `%28`, `%29`); the rest, accents included, stays as it is.
     - To a section of the same document: `[texto](#Título%20de%20la%20sección)`, `[texto](#Validación%20de%20varios%20IBAN%20%28nuevo%29)`.
     - To another document: the path relative to the current one, `[texto](Análisis%20-%20Alta%20de%20contrato.md#Título%20de%20la%20sección)`.

8. **Code blocks**:
   - Only when they add something (an important evaluation, a query, a business rule that isn't obvious), and only the minimum needed.
   - Right after the paragraph or sentence that mentions them. Never grouped further down.
   - With the language name on the block.
   - In a fragment, the first line is the function's signature, and omitted code is marked with `...` in the language's comment syntax (`#...`, `//...`, `--...`) before, between and after the lines shown. Lines from elsewhere in the function can be included when they give context, for example where the evaluated variable comes from.
   - Copy the code as it is in the project, without rewriting or cleaning it. The only additions are the omission marks.
   - In evolutivo mode, also show the code of the parts the change may affect or that are critical for it, even if a plain analysis wouldn't show it.

9. **Only what is verified**: everything stated was read in the code. What is deduced but can't be checked (a project that isn't available, configuration on a server, the real data of a table) is marked "(sin verificar)" and listed in "Puntos no verificados" with what would be needed to check it.

## Example section

````markdown
### Validación y guardado del contrato en la API de contratos

- **Entorno**: back
- **Proyectos**: API contratos, API clientes
- **Bases de datos**:
  - API contratos: `contratos_bd` → tablas `contrato`, `alta`

Todo empieza en el endpoint `POST /contratos` (`api-contratos/src/controllers/contratos.py` → `crear_contrato`), que recibe el formulario que manda el portal en [Envío del alta](#…). Se comprueba que vienen NIF e IBAN; si falta alguno, se responde 400 sin seguir.

Después se llama a `evaluar_renovacion_contrato`, que empieza pidiendo los datos del cliente a la API de clientes con `obtener_datos_cliente` y los guarda para más adelante.

Antes de usarlos, calcula datos del propio contrato: el consumo anual, los días que faltan para que venza y si es gran consumidor (más de 50.000 kWh al año).

Con los datos del cliente que obtuvo al principio, evalúa si puede renovar: si está de baja o tiene deuda pendiente, se apunta como motivo de rechazo. La evaluación es esta:

```python
def evaluar_renovacion_contrato(contrato: dict) -> dict:
    datos_cliente = obtener_datos_cliente(contrato["id_cliente"])
    #...
    if not datos_cliente["activo"]:
        motivos_rechazo.append("Cliente dado de baja")
    #...
```

Si no hay motivos de rechazo, se guardan el contrato en `contrato` y el alta en `alta` dentro de la misma transacción, y se responde al portal con el id del contrato, que lo muestra al agente en [Resultado del alta en el portal](#…).
````
