# Sistemas instalables

Un **sistema** es una funcionalidad opcional que no está activa al clonar el repo: cada equipo instala los que quiera. Por ahora hay tres: `docs` (documentación), `tasks` (tareas) y `logbook` (bitácora).

Para instalar, actualizar o quitar uno, pídeselo a Copilot ("instala el sistema de documentación"). La skill `install-update-systems` te pregunta las opciones y te enseña cada cambio antes de hacerlo. El estado de los sistemas en el equipo sale en `check_copilot_config`, en el grupo `systems`.

## Compartidos con Claude Code

Esta rama (`copilot-code`, en `~/.copilot`) y la de Claude Code (`claude-code`, en `~/.claude`) tienen los mismos sistemas y comparten sus instancias: las dos registran las mismas carpetas y leen la misma configuración de la instancia (`.claude/systems/<id>.json`) y sus reglas (`.claude/CLAUDE.md`, que Copilot también carga). Por eso la carpeta de la instancia sigue llamándose `.claude/` y el historial `claude-commits` conserva su nombre.

- Si un sistema ya está instalado desde Claude Code, instálalo aquí con `--adopt` en la misma carpeta: se conservan su idioma, sus opciones y su sección de reglas.
- La versión de cada sistema y sus migraciones tienen que ser las mismas en las dos ramas. Si migras una instancia desde una de ellas, la otra tiene que tener ya esa versión, o verá la instancia más nueva que su lógica.

## Instalador e instalado

Cada sistema tiene dos partes, y solo una necesita actualizarse a mano:

| Parte | Dónde vive | Cómo se actualiza |
|---|---|---|
| **Lógica**: skills, hooks, plantillas y migraciones | `~/.copilot/systems/<id>/` (versionado) | Sola, con el `git pull` del repo. El plugin se carga directamente desde aquí, sin copiarse. |
| **Instancia**: tus notas y las opciones que elegiste al instalar | La carpeta que elijas, fuera de `~/.copilot` | Con migraciones, cuando la nueva versión cambia algo que afecta a los datos (una plantilla, un campo, la estructura). |

En cada equipo, y sin versionar:

- `~/.copilot/systems.machine.json`: qué sistemas están instalados y dónde está cada instancia.
- `~/.copilot/systems-enabled/<id>`: un symlink por sistema activo. Copilot CLI carga cada uno como plugin con su propio `--plugin-dir`, que pasan `copilot_setup` y el alias `copilot`. La extensión de VS Code no lo pasa, así que ahí los sistemas no están activos.
- Los permisos de cada instancia van en `settings.machine.json` (los aplican el alias `copilot` y el hook de permisos).

Dentro de cada instancia, para que viaje con ella si la sincronizas entre equipos:

- `.claude/systems/<id>.json`: idioma de las notas, opciones de la instalación, **versión de los datos** y `labels`, una copia de los textos del idioma (nombres de campos, secciones y carpetas). Al estar aquí, una migración aplicada en un equipo no se repite en otro, y cambiar un locale en el repo no altera las notas ya instaladas.
- `.claude/CLAUDE.md`: las reglas de la instancia, con una sección por sistema entre `<!-- system:<id>:start -->` y `<!-- system:<id>:end -->`. Fuera de esas secciones puedes escribir lo que quieras.

## Estructura de un sistema

```
systems/<id>/
├── .claude-plugin/plugin.json   nombre y descripción del plugin (sin versión: la versión está en system.json)
├── system.json                  manifiesto: lo que necesita y lo que pregunta al instalarse
├── hooks/hooks.json             un UserPromptSubmit que, en el primer mensaje de la sesión, le dice a Copilot dónde están las instancias
├── skills/<nombre>/SKILL.md     lo que Copilot sabe hacer con el sistema (se invocan como /<id>:<nombre>)
├── locales/<idioma>.json        textos de las notas en cada idioma: labels (campos, secciones, carpetas…),
│                                defaults (valores por defecto de las opciones) y workflows (flujos predefinidos)
├── templates/                   archivos que el instalador copia o rellena ($field_x, $folder_x… se sustituyen)
├── scripts/<id>.py              opcional: la parte mecánica del sistema (crear notas, validar…), que usan sus skills
└── migrations/<versión>/        cambios para llevar las instancias a esa versión
    ├── MIGRATION.md             qué cambia, por qué y a qué notas afecta
    └── migrate.py               opcional, si el cambio es mecánico: recibe la ruta de la instancia y acepta --dry-run
```

## El manifiesto (`system.json`)

| Campo | Para qué |
|---|---|
| `id`, `name`, `version`, `description` | Identidad. `version` sigue el formato `X.Y.Z` y se sube con cada cambio. |
| `requires` | `obsidian`: `required`, `recommended` o `none`. `obsidian_plugins`: los plugins de comunidad `required` y `optional`. |
| `integrates_with` | Otros sistemas con los que se conecta si están instalados. |
| `instance` | `multiple`: si admite varias instancias. `modes`: `new` (crear la carpeta) y/o `adopt` (usar una que ya existe). |
| `options` | Lo que se pregunta al instalar, cada una con su `type`, su `default` y su `description`. Tipos: `choice` (uno de `options`, o `from: locales` para el idioma), `list` (valores separados por comas; `allow_empty` deja el campo libre), `text` y `workflow` (un flujo predefinido de `presets` o uno a medida en un JSON). Un `default` `locale:<clave>` se toma del idioma elegido. `only_for` limita una opción a un modo. Se pueden cambiar después con `systems.py configure`, salvo el idioma. |
| `permissions` | `read` y `edit`: `allow`, `ask` o `deny`. Se escriben en `settings.machine.json` para la carpeta de la instancia. |
| `scaffold` | `folders` y `files` (plantilla → destino) que se crean en la instancia al instalar. Lo que ya existe se conserva. `"when": "new_vault"` crea el archivo solo si la instancia no está ya en un vault (por ejemplo `.obsidian/app.json`). |
| `post_install` | Comandos del sistema (`scripts/x.py render --path {path}`) que se ejecutan al instalar y tras cada `configure`, para generar lo que depende de las opciones. |
| `context` | El texto que el hook pasa a Copilot al empezar cada sesión. `{instances}` se sustituye por la lista de instancias. |
| `context_command` | Opcional: comando del sistema que añade líneas a ese contexto (recibe `--path` y `--cwd`; si falla o tarda más de 5 segundos, no añade nada). |

Opciones que tienen todos los sistemas:

- `language`: el idioma de las notas que escribe Copilot. Las opciones son los archivos de `locales/`.
- `history`: quién lleva el historial git de las notas.
  - `claude-commits`: Copilot guarda cada cambio con un commit local y nunca hace push.
  - `obsidian-git`: lo hace el plugin Obsidian Git.
  - `manual`: lo llevas tú.

## Sistemas disponibles

| Sistema | Qué hace |
|---|---|
| `docs` | Vaults de documentación, uno o varios, nuevos o ya existentes. Copilot los lee libremente. Para editar te explica el cambio y te pide permiso. Cada vault tiene un índice de su estructura en `.claude/CLAUDE.md`, que genera la skill `docs:index`. Los enlaces son Markdown estándar con ruta relativa, como en todos los sistemas. |
| `tasks` | Una nota por tarea, en su carpeta con sus recursos y la copia de la tarea remota. Tiene id, prioridad, estado con su razón (validado contra un flujo: libre, simple, kanban o uno propio, dibujado en Mermaid), estado personal, dificultad, tipo, fechas, contactos y proyectos (notas enlazadas), y relaciones: padre, dependencias (orden de desarrollo) y relacionadas. Secciones: resumen, checklist, análisis y resumen técnico por áreas (hecho y pendiente), pasos para aplicarla e historial de estados. Skills: `tasks:new`, `tasks:open` (trabajar en una tarea y mantenerla al día; si la carpeta de la tarea tiene documentos de diseño con sus propios pasos, como un evolutivo, los lee para retomarla y los enlaza desde la nota en vez de copiarlos) y `tasks:tasks`. Los enlaces del cuerpo de las notas son Markdown estándar con ruta relativa, como en todos los sistemas; los de las propiedades son siempre `[[nota]]`. |
| `logbook` | Una nota por día (`2026/11/2026-11-23.md`): checklist del día, microtareas, diario con hora y cierre con lo pendiente y su razón, que pasa solo al día siguiente. Enlaza las tareas trabajadas cada día y convierte en tarea una microtarea que crece. Skills: `logbook:today` y `logbook:close`. Los enlaces siguen la misma regla que en `tasks`. |

## Crear un sistema nuevo

1. Copia la estructura de `docs/` y cambia el `id`, el `name` y la descripción en `system.json` y `plugin.json`.
2. Define las `options` con valores por defecto, para que cualquiera pueda instalarlo aceptando lo que se le propone. Nada personal en el repo.
3. Escribe las skills en inglés. Los textos que acaban en las notas van en `locales/`.
4. Si el sistema tiene una parte mecánica (crear notas con una estructura fija, validar valores), ponla en `scripts/<id>.py`: en inglés, solo con la librería estándar y usando los módulos compartidos de `scripts-tools/tools` (`_frontmatter`, `_notes`, `_systems`). Que lea los nombres de campos y secciones de los `labels` de la instancia, no de los locales.
5. Comprueba que Copilot lo carga: `copilot --plugin-dir systems/<id> plugin list` y `copilot --plugin-dir systems/<id> skill list`. Copilot no tiene un comando para validar plugins.
6. Pruébalo en una carpeta temporal: pide a Copilot que lo instale ahí con `--dry-run` y después de verdad.

Al cambiar un sistema que ya está instalado en algún equipo, sube su `version` y, si el cambio afecta a los datos de las instancias, añade la migración correspondiente.
