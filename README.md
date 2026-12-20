# claude-global-config (rama `copilot-code`)

Mi configuración global de GitHub Copilot CLI (`~/.copilot`), versionada en git. Es la misma que uso con Claude Code, adaptada a Copilot para trabajar igual con los dos.

### Ramas

| Rama | Herramienta | Carpeta |
|---|---|---|
| `claude-code` | Claude Code | `~/.claude` |
| `copilot-code` | GitHub Copilot CLI | `~/.copilot` (esta rama, con historial propio) |

Las dos ramas comparten las instancias de los sistemas instalables (las mismas carpetas de notas). Por eso la versión de cada sistema debe ser la misma en las dos (ver [Sistemas instalables](#-sistemas-instalables)).

### Qué cambia respecto a Claude Code

| En Claude Code (`~/.claude`) | En Copilot CLI (`~/.copilot`) | Por qué |
|---|---|---|
| `CLAUDE.md` | `copilot-instructions.md` | Es el archivo de instrucciones personales que carga Copilot en todas las sesiones |
| `.claude/CLAUDE.md` | `.github/copilot-instructions.md` | Instrucciones del repo cuando abres Copilot en `~/.copilot` |
| `permissions` de `settings.json` | `permissions.json` | Copilot no lee reglas allow/ask/deny del `settings.json` del usuario. Las aplican un hook `PreToolUse` y los flags que añade el alias `copilot` |
| `hooks` de `settings.json` | `hooks/global.json` | Mismos eventos (Copilot acepta los nombres de Claude Code). El contexto se da en el primer mensaje de cada sesión |
| alias `claude --settings ... --plugin-dir ...` | alias `copilot` → `internal/launch.py` | Copilot necesita un `--plugin-dir` por plugin y no tiene `--settings` |
| `claude_tools`, `claude_setup`, `check_claude_config`, `code_claude` | `copilot_tools`, `copilot_setup`, `check_copilot_config`, `code_copilot` | Los comandos de las dos ramas conviven en `~/.local/bin` |
| `manage_workspace`, `manage_permission_directories`, `support_tools`, `hello_world` | los mismos con el sufijo `_copilot` | Igual: no pisan a los de Claude Code |
| `claude-config-guide`, `install-update-claude-config` | `copilot-config-guide`, `install-update-copilot-config` | |

## 🎯 Finalidad

- **Replicarla en cualquier equipo** con un `clone`, sin tener que reconstruir a mano permisos, skills, statusline y herramientas.
- **Tener historial de cambios**: si una modificación en los permisos, los hooks o las instrucciones globales empeora el comportamiento, puedo ver qué cambió y revertirlo.
- **Servir de referencia a otras personas**: las skills, la statusline y los scripts son públicos a propósito, por si a alguien le sirven como punto de partida.

Lo que **no** es: un backup de mi entorno. No incluye cuentas, sesiones, logs ni nada atado a una máquina concreta. El `.gitignore` ignora todo por defecto (así quedan fuera `config.json`, `session-state/`, `logs/`, `installed-plugins/` y el resto del estado de Copilot) y solo deja pasar la configuración reutilizable; aun así, bloquea `config.json`, `settings.local.json`, `settings.machine.json`, `workspace.machine.json`, `systems.machine.json`, `systems-enabled/`, `hook-state/`, `backups/`, `.env`, claves (`*.key`, `*.pem`) y el `venv` de `scripts-tools`. Las notas de los sistemas instalables tampoco están aquí: viven en sus propias carpetas, fuera del repo.

### Qué hay en el repo

```
~/.copilot
├── copilot-instructions.md           # instrucciones globales, se cargan en todas las sesiones
├── .github/copilot-instructions.md   # reglas para mantener este repo (solo se cargan al abrir Copilot en ~/.copilot)
├── settings.json           # statusline, sin Co-authored-by, sin memoria (común a todos los equipos)
├── permissions.json        # reglas allow / ask / deny (común a todos los equipos)
├── hooks/global.json       # hooks: contexto de cada sesión y guardas de permisos y de proyectos
├── settings.machine.json   # NO versionado: acceso y directorios solo de este equipo
├── workspace.machine.json  # NO versionado: carpetas de proyectos, usuario de GitHub y repos de este equipo
├── systems.machine.json    # NO versionado: sistemas instalados en este equipo y dónde está cada instancia
├── systems-enabled/        # NO versionado: un symlink por sistema activo (cada uno se carga con su --plugin-dir)
├── statusline.sh           # barra de estado bajo el chat
├── statusline.py           # modo, contexto y cuota global de la cuenta activa de Copilot
├── skills/                 # skills propias (una carpeta por skill con su SKILL.md)
│   ├── analyze-process-flow/
│   ├── copilot-config-guide/
│   ├── coding-rules/
│   ├── estimate-task-time/
│   ├── evolve-process-flow/
│   ├── generate-claude-md-code-project/
│   ├── git-usage-rules/
│   ├── install-update-copilot-config/
│   └── install-update-systems/
├── systems/                # sistemas instalables: no están activos hasta que se instalan en un equipo
│   ├── README.md           # qué es un sistema, su manifiesto, instancias y migraciones
│   ├── docs/               # vaults de documentación
│   ├── tasks/              # una nota por tarea
│   └── logbook/            # bitácora: una nota por día
└── scripts-tools/          # scripts en Python relacionados con Copilot CLI
    ├── tools/              # comandos para ti: se enlazan en ~/.local/bin (_*.py: módulos compartidos, no son comandos)
    ├── internal/           # utilidades que solo usan Copilot, los hooks y los sistemas (no se enlazan)
    ├── install.py          # crea los symlinks en ~/.local/bin
    ├── uninstall.py        # los elimina
    └── requirements.txt
```

### Idiomas del repo

Los cambios se hablan y se diseñan en español. Lo que lee Copilot (skills, archivos de instrucciones, código y comentarios) se guarda en inglés. Lo que leen las personas (los README y el resto de la documentación) va en español.

Excepción: en `scripts-tools`, las docstrings, los comentarios y los textos de ayuda de argparse van en español, porque son la ayuda que ves con `copilot_tools`. Los nombres de variables y funciones siguen en inglés.

---

# 🛠️ Instalación

Pensada para Linux nativo y para WSL.

### 1. Dependencias del sistema

```bash
sudo apt install git jq python3 python3-venv
```

- `jq`: utilidad JSON que comprueba `check_copilot_config`; la statusline procesa el JSON con Python.
- `python3` y `python3-venv`: para `scripts-tools`.
- Opcional: la CLI `code` de VS Code, para el comando `code_copilot` (en VS Code: *Command Palette > Shell Command: Install 'code' command in PATH*).

### 2. Instalar Copilot CLI

Sigue la [guía oficial](https://docs.github.com/copilot/how-tos/copilot-cli) (por ejemplo `npm install -g @github/copilot`) e inicia sesión una vez con `copilot login`. Eso crea `~/.copilot` con tu cuenta y su estado.

### 3. Traer la configuración a `~/.copilot`

El repo **es** la carpeta `~/.copilot`, así que se clona directamente ahí.

**Si `~/.copilot` no existe:**

```bash
git clone -b copilot-code git@github.com:m0usedev/claude-global-config.git ~/.copilot
```

**Si ya existe** (lo normal tras instalar Copilot CLI), conviértela en el repo sin tocar tu cuenta ni tus sesiones:

```bash
cd ~/.copilot

# Aparta los archivos que el repo va a traer, si ya los tienes
mkdir -p ~/copilot-backup
mv copilot-instructions.md settings.json README.md statusline.sh statusline.py ~/copilot-backup/ 2>/dev/null

git init
git remote add origin git@github.com:m0usedev/claude-global-config.git
git fetch origin copilot-code
git checkout -t origin/copilot-code
```

Si `git checkout` se queja de que algún archivo *would be overwritten*, muévelo también a `~/copilot-backup` y repite.

### 4. Completar la instalación con Copilot (recomendado)

Con el repo ya clonado, abre Copilot en `~/.copilot` y pídele que instale o actualice la configuración (o usa `/install-update-copilot-config`). La skill ejecuta `check_copilot_config`, te enseña qué falta y te guía para arreglar cada cosa: dependencias, `venv`, comandos, statusline, acceso base del equipo y alias `copilot`. También te enseña los [sistemas instalables](#-sistemas-instalables) disponibles, por si quieres alguno. Si prefieres hacerlo a mano, sigue los pasos 5 a 7.

Para actualizar en el futuro, pídele lo mismo. La skill hace `git fetch`, te enseña qué commits llegan antes de hacer `git pull` y vuelve a instalar lo que haya cambiado. Si los sistemas que tienes instalados necesitan aplicar cambios a tus notas, te guía para hacerlo.

### 5. Instalar `scripts-tools`

```bash
cd ~/.copilot/scripts-tools
python3 -m venv venv
source ./venv/bin/activate
pip install -r requirements.txt
deactivate

python3 ~/.copilot/scripts-tools/install.py
```

`install.py` da permisos de ejecución a cada script de `tools/` y crea un symlink sin la extensión `.py` en `~/.local/bin`. Comprueba que esa carpeta está en tu `PATH`:

```bash
echo $PATH | tr ':' '\n' | grep .local/bin
```

Si no aparece, añade a tu `~/.zshrc` (o `~/.bashrc`):

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Si la statusline no aparece, dale permisos de ejecución:

```bash
chmod +x ~/.copilot/statusline.sh
```

### 6. Alias `copilot` y ajustes propios del equipo

Copilot CLI no carga por su cuenta nada de esto:

- **Los permisos** de `permissions.json`: no lee reglas allow/ask/deny del `settings.json` del usuario, solo flags en cada ejecución (`--allow-tool`, `--deny-tool`, `--add-dir`).
- **Lo que es solo de este equipo** (el acceso base y los directorios con permisos propios), que va en `~/.copilot/settings.machine.json` y no se versiona.
- **Los plugins de los [sistemas instalados](#-sistemas-instalables)**: necesita un `--plugin-dir` por plugin.

Por eso `copilot` se arranca con un lanzador, `scripts-tools/internal/launch.py`, que añade esos flags delante de los tuyos:

- `copilot_setup` ya lo hace.
- Para `copilot` a secas en la terminal, un alias en `~/.zshrc` (o `~/.bashrc`):

  ```bash
  alias copilot='python3 "$HOME/.copilot/scripts-tools/internal/launch.py"'
  ```

  Con un subcomando (`copilot login`, `copilot plugin list`…) el lanzador ejecuta Copilot tal cual. `python3 ~/.copilot/scripts-tools/internal/launch.py --print-args` enseña la línea que ejecutaría.

- **La extensión de VS Code y el Copilot del IDE no pasan por el alias**: ahí no están los plugins de los sistemas ni los flags. Las reglas `deny` y `ask` sí se aplican, porque las hace cumplir el hook `PreToolUse` de `hooks/global.json`, que Copilot CLI carga siempre.

Elige el acceso base del equipo:

```bash
manage_permission_directories_copilot set-base-access full      # acceso a todo el equipo (--allow-all-paths)
manage_permission_directories_copilot set-base-access project   # solo donde abras Copilot
```

Opcional: dile a Copilot dónde están tus proyectos y cuál es tu GitHub con el menú guiado de `manage_workspace_copilot` (ver [Proyectos y GitHub](#proyectos-y-github-manage_workspace_copilot)).

### 7. Comprobar que todo funciona

```bash
check_copilot_config    # revisa dependencias, repo, venv, comandos, statusline, settings.machine.json, permisos, hooks, workspace, alias y sistemas
copilot_tools           # lista los comandos para elegir uno con las flechas y ver su ayuda
hello_world_copilot     # debe imprimir "hello world!"
copilot_setup normal    # arranca Copilot; debajo del chat debe verse la statusline
```

### Desinstalar `scripts-tools`

```bash
python3 ~/.copilot/scripts-tools/uninstall.py
```

Solo elimina los symlinks de `~/.local/bin` que apuntan a `scripts-tools/tools`; no toca los scripts originales ni nada que no haya creado `install.py`.

---

# 🚀 Utilidades y forma de uso

## Arrancar Copilot con un perfil: `copilot_setup`

```bash
copilot_setup <super-easy|easy|normal|hard>
```

| Perfil | Modo | Modelo | Effort | Para qué |
|---|---|---|---|---|
| `super-easy` | interactive | GPT-6 Luna | medium | tareas triviales |
| `easy` | interactive | GPT-6 Luna | high | tareas sencillas que requieren algo más de cuidado |
| `normal` | interactive | GPT-6.1 Terra | medium | el día a día |
| `hard` | interactive | GPT-6.2 Sol | high | tareas complejas |

Todos los perfiles arrancan en **interactive** (`--mode interactive`): Copilot te pregunta y te pide permisos. Si quieres que trabaje de forma autónoma, pasa a **autopilot** en la sesión con `Shift+Tab` o `/autopilot`; ahí los permisos que normalmente preguntaría se deniegan, así que solo funcionan las herramientas ya permitidas en `permissions.json`. Copilot no tiene un interruptor de thinking aparte, así que el razonamiento lo marca el effort (`--reasoning-effort`). Como el alias `copilot`, añade los plugins de los sistemas, los directorios extra y los permisos que se pueden pasar como flags.

Los perfiles se definen solo en `scripts-tools/tools/copilot_setup.py`. Si cambias uno, cámbialo ahí.

## `copilot-instructions.md`: instrucciones globales

Copilot las carga en todas las sesiones, en cualquier proyecto. Tiene cinco bloques:

- **Idioma**: Copilot responde en español salvo que el mensaje pida inglés, y el código, los identificadores, los mensajes de commit y los términos técnicos se quedan en su forma original.
- **Herramientas** (`Toolbox`): Copilot tiene presentes tus comandos, skills y sistemas (los lista el hook `toolbox.py context` con el primer mensaje de la sesión). Cuando uno encaja con lo que estás haciendo, o con algo que vas a hacer a mano, te lo recomienda o te lo recuerda en una línea al final de su respuesta. Si un sistema que no tienes instalado ayudaría, te lo comenta una vez. No insiste si no le haces caso.
- **Leer notas: primero los metadatos**: Copilot lee las notas por niveles para cargar lo mínimo. Primero el índice de la carpeta, si lo hay; luego solo los campos de metadatos que necesita (`notes.py meta --fields`, y con `--where` o `--term` solo las notas de un valor o de un proyecto, tecnología o contacto); luego todos los metadatos; y el cuerpo, solo si hace falta, desde la línea donde empieza (sin volver a cargar los metadatos). Vale para cualquier nota Markdown, haya o no sistemas instalados; las skills de cada sistema añaden cómo se organizan sus notas.
- **Git**: antes de cualquier comando git, Copilot carga y sigue la skill `git-usage-rules`. Va aquí para que se cumpla siempre, sin depender de que Copilot decida cargar la skill. También fija que tú eres el único autor de commits, tags y PR: Copilot nunca añade `Co-Authored-By` ni ninguna mención a Copilot o a la IA (además, `settings.json` lo desactiva con `includeCoAuthoredBy: false`).
- **Trabajar entre proyectos**: las reglas para moverse a otro proyecto y para usar GitHub (ver [Proyectos y GitHub](#proyectos-y-github-manage_workspace_copilot)). Las instancias de los [sistemas instalados](#-sistemas-instalables) no cuentan como otros proyectos: Copilot trabaja en ellas desde cualquier proyecto, con las skills y los permisos de su sistema.
- **Permisos**: dónde están las reglas y qué hacer cuando el hook deniega algo.

Las reglas de un proyecto concreto van en el `CLAUDE.md` o el `AGENTS.md` de ese proyecto, no aquí. Copilot lee los dos, igual que `.github/copilot-instructions.md`. La skill `generate-claude-md-code-project` genera un `CLAUDE.md`, que sirve a la vez para Copilot y para Claude Code.

## `.github/copilot-instructions.md`: mantenimiento de este repo

Solo se carga cuando abres Copilot dentro de `~/.copilot`, así que no afecta a tus otros proyectos. Le pide a Copilot que, tras cualquier cambio en el repo, revise si hay que actualizar los README u otra documentación, y fija los idiomas (ver [Idiomas del repo](#idiomas-del-repo)). También le pide que, al añadir o cambiar un script, lo ponga en `tools/` si es un comando para ti o en `internal/` si solo lo usa Copilot, y que mantenga al día su docstring, que es la ayuda que muestra `copilot_tools`. Al cambiar un sistema de `systems/`, le pide que suba su versión y que añada una migración si el cambio afecta a las notas ya instaladas, y le recuerda que la rama `claude-code` comparte las instancias, así que los dos tienen que ir a la par.

## Permisos: `permissions.json`

Copilot CLI no lee reglas de permisos del `settings.json` del usuario: solo admite flags en cada ejecución (`--allow-tool`, `--deny-tool`, `--add-dir`) y las reglas de una organización. Por eso las reglas están en `permissions.json`, con la misma sintaxis que en Claude Code (`Bash(...)`, `Read(...)`, `Edit(...)`), y se aplican de dos formas:

- **Hook `PreToolUse`** (`internal/permissions.py guard`): antes de cada herramienta, deniega lo que cubre una regla `deny` y hace preguntar lo que cubre una `ask`. Se cumplen todas, incluso las que no tienen equivalente en flags (`rm -rf *`, `git -C * push*`). En los comandos compuestos (`a && b | c`) mira cada parte.
- **Flags del alias `copilot`** (`internal/launch.py`) y de `copilot_setup`: traducen a `--allow-tool` / `--deny-tool` lo que Copilot entiende. Copilot solo distingue el comando y su primer subcomando (`shell(git status)`, `shell(python3)`), así que las reglas con opciones (`git branch -a*`) o con más palabras no se traducen. Las de solo lectura no hacen falta: Copilot ya ejecuta sin preguntar los comandos que reconoce como de solo lectura.

Para probar una regla: `python3 ~/.copilot/scripts-tools/internal/permissions.py check Bash "git push origin"`.

| Tipo | Qué incluye |
|---|---|
| **allow** (sin preguntar) | `npm run/test/list/outdated/audit/ci/install`, `python`, `python3`, `python -m venv`, `pip list`, `pip freeze`, `pytest`, `mkdir`, `touch`, `chmod +x`; git de solo lectura (`status`, `diff`, `log`, `show`, `blame`, `grep`, `branch` para listar, `tag -l`, `remote -v`, `stash list`, `fetch`, `ls-remote`, y `fetch`/`rev-list`/`remote -v` con `git -C`…) y `git switch`; `gh repo list/view` y `gh search`; `copilot_tools`, `manage_workspace_copilot` (`list`, `projects`). Como `python3` está permitido, las utilidades de `scripts-tools/internal` también se ejecutan sin preguntar, salvo `unlock` |
| **ask** (pregunta antes) | git que cambia lo local (`add`, `commit`, `checkout`, `restore`, `reset`, `rebase`, `merge`, `pull`, `cherry-pick`, `revert`, `rm`, `mv`, `stash push/pop/drop`, borrar o renombrar ramas y tags); instalar o desinstalar paquetes (`npm uninstall`, `npm install -g`, `npx`, `pip install/uninstall`); `sudo`, `curl`, `wget`, `kill`; `internal/workspace.py unlock` (dar permiso para editar otro proyecto) |
| **deny** (bloqueado) | `git push` y `git clean` (también sin argumentos y con `git -C`), `npm publish`, `rm -rf`; leer o editar secretos: `.env`, `secrets/`, `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.npmrc`, `~/.pypirc`, `~/.docker/config.json`, `*.pem`, `*.p12`, `*.pfx`, `id_rsa*`, `id_ed25519*` |

Las reglas `deny` ganan a las `ask`, y las dos a cualquier `allow`. Las listas de `permissions.json` y `settings.machine.json` se suman.

- `defaultMode: acceptEdits`: el alias pasa `--allow-tool=write`, así que Copilot edita sin preguntar dentro de los directorios a los que tiene acceso, salvo lo que cubran `deny` y `ask`. Cualquier comando que no esté en `allow` pregunta.
- `additionalDirectories: []`: en el archivo común no se da acceso extra. El acceso base de cada equipo va en `settings.machine.json` (ver la instalación, paso 6): cada directorio pasa como `--add-dir`, y `/` (acceso total) como `--allow-all-paths`.

### Directorios con permisos propios: `manage_permission_directories_copilot`

Además del acceso base, cada directorio puede tener su propio nivel. Se hace con reglas `Read(...)` y `Edit(...)` dentro de `allow`, `ask` o `deny`:

```json
"deny":  ["Read(//opt/secretos/**)", "Edit(//opt/secretos/**)"],
"allow": ["Edit(~/proyectos/**)"]
```

Ojo con la sintaxis de las rutas en las reglas: `//ruta` es absoluta, `~/ruta` parte del home, **`/ruta` es relativa a `~/.copilot`**, no a la raíz del disco, `./ruta` es relativa a la carpeta de trabajo y sin barra (`.env`, `secrets/**`) vale en cualquier carpeta.

`manage_permission_directories_copilot` se encarga de esa sintaxis:

```bash
manage_permission_directories_copilot          # menú: ver, añadir, editar y eliminar directorios
manage_permission_directories_copilot list     # solo muestra los directorios por nivel
```

Muestra los directorios de `permissions.json` (solo lectura) y de `settings.machine.json`, y guarda los cambios en `settings.machine.json` después de hacer una copia en `~/.copilot/backups/`. Un `deny` bloquea las herramientas de archivos de Copilot (leer, editar, buscar), pero no garantiza bloquear comandos de shell como `cat`.

## Hooks: `hooks/global.json`

Copilot CLI carga los hooks de usuario de `~/.copilot/hooks/*.json`. Acepta los nombres de evento de Claude Code y les pasa los campos con los nombres de Claude (`session_id`, `tool_name`, `tool_input`). Los scripts aceptan también el formato propio de Copilot (`sessionId`, `toolName`, `toolArgs`), por si cambia.

| Evento | Comando | Qué hace |
|---|---|---|
| `UserPromptSubmit` | `internal/workspace.py context` | Con el primer mensaje de cada sesión le pasa a Copilot un resumen del workspace: carpetas de proyectos, usuario de GitHub, repos asociados y en qué proyecto está. No añade nada si no has configurado el workspace. |
| `UserPromptSubmit` | `internal/toolbox.py context` | Con el primer mensaje le pasa a Copilot un resumen de lo que trae la configuración: los comandos de `scripts-tools` con su resumen, las skills propias y los sistemas instalados y disponibles. Sale de las docstrings, los `SKILL.md` y los `system.json`, así que no hay que mantener ninguna lista a mano. Con él Copilot te recomienda o recuerda lo que te sirva (ver la regla `Toolbox` de las [instrucciones globales](#copilot-instructionsmd-instrucciones-globales)). |
| `PreToolUse` | `internal/permissions.py guard` | Aplica las reglas `deny` y `ask` de los permisos (ver [Permisos](#permisos-permissionsjson)). Si no puede leer las reglas, deniega la llamada y dice por qué. |
| `PreToolUse` | `internal/workspace.py guard` | Bloquea las ediciones en un proyecto distinto del actual que no hayas desbloqueado. No bloquea las instancias de los sistemas instalados: ahí deciden los permisos de cada sistema. Si el propio hook falla, deja pasar la edición y lo avisa. |

El contexto se da en `UserPromptSubmit`, y no en `SessionStart`, porque es el evento para el que Copilot documenta `additionalContext`. Para no repetirlo en cada mensaje, cada hook marca en `~/.copilot/hook-state/` que ya lo dio en esa sesión. Todos llaman al script por su ruta (`~/.copilot/scripts-tools/internal/<script>.py`) con `python3` y solo usan la librería estándar, así que funcionan aunque no exista el `venv`. Cada sistema instalado añade además su propio hook, que le dice a Copilot dónde están sus instancias (ver [Sistemas instalables](#-sistemas-instalables)). `docs` y `tasks` añaden también un `PostToolUse` (apunta las notas que edita Copilot) y un `Stop` (al acabar el turno, revisa las que Copilot no actualizó con su script).

## `settings.json`

- `includeCoAuthoredBy: false`: Copilot no añade `Co-authored-by` a los commits. El único autor eres tú.
- `memory: false`: Copilot no guarda memoria entre sesiones.
- `statusLine`: ejecuta `~/.copilot/statusline.sh`.

El idioma de las respuestas lo fijan las instrucciones globales, porque Copilot no tiene un ajuste de idioma. Tampoco tiene effort por modelo: el effort se elige con `copilot_setup`, con `/model` o con `effortLevel`, que aquí no se fija.

## Proyectos y GitHub: `manage_workspace_copilot`

Sirve para que Copilot sepa dónde están tus proyectos en el equipo, pueda moverse entre ellos y compararlos con GitHub.

```bash
manage_workspace_copilot
```

Abre un menú guiado. Cada vez que vuelve al menú te enseña cómo está configurado: tu usuario de GitHub, las carpetas raíz con cuántos proyectos git tiene cada una y los repos asociados, avisando de las carpetas que ya no existen. Desde ahí puedes:

- añadir, editar o quitar carpetas raíz (con una descripción opcional, por ejemplo `trabajo` o `personal`). Al añadir, primero te sugiere las carpetas de tu home que contienen proyectos git, ordenadas por cuántos tienen. La elegida queda escrita en el campo de la ruta para que puedas afinarla, o puedes escribir otra;
- poner o cambiar tu usuario de GitHub;
- asociar una carpeta a un repo, eligiéndola de la lista de proyectos encontrados o escribiendo otra; te sugiere el repo a partir de su `origin` o de `<tu-usuario>/<carpeta>`;
- editar o quitar esas asociaciones;
- ver los proyectos con su repo y si van por delante o por detrás del remoto (con `git fetch` opcional).

Al escribir una ruta, `Tab` o `/` despliegan las carpetas que hay en ese punto para autocompletar, y `~` funciona. Mientras escribes, el menú comprueba que la carpeta existe y que no es ya una carpeta raíz. Si no cumple, te dice por qué y no te deja confirmarla. El repo se valida igual: tiene que tener el formato `owner/repo`.

`manage_workspace_copilot list` y `manage_workspace_copilot projects [--fetch]` solo muestran. Si tienes instalado un sistema con catálogos (docs o tasks), `projects` añade una columna con el término del catálogo de proyectos de cada uno, o «no catalog term» si aún no lo tiene. Los subcomandos con parámetros (`add-root`, `set-github`, `link`…) existen para que Copilot pueda configurarlo si se lo pides, porque él no puede manejar el menú. Están todos en `copilot_tools manage_workspace_copilot`.

- **Carpetas raíz**: puedes tener varias y organizarlas como quieras. Al añadir una, también se añade a `additionalDirectories` de `settings.machine.json`, así que Copilot la lee sin preguntar aunque el acceso base sea `project`.
- **Qué es un proyecto**: subiendo desde un archivo, la primera carpeta con `.git`, `.github` o `.claude`, o con un repo asociado. Si no hay ninguna, la carpeta de primer nivel dentro de la raíz.
- **Repo de un proyecto**: el que asocies con `link`; si no, su `origin`; si no tiene, Copilot lo busca entre los repos de tu usuario de GitHub. `gh` es opcional: sin él Copilot puede comparar con `git fetch`, pero no listar tus repos.
- Todo se guarda en `~/.copilot/workspace.machine.json`, que no se versiona.

### Reglas al moverse a otro proyecto

Están en las instrucciones globales. El proyecto actual es en el que abriste Copilot, y en él trabaja con normalidad. Si necesita otro:

1. **Mandan sus reglas**: antes de trabajar en él lee su `AGENTS.md`, `CLAUDE.md`, `.claude/CLAUDE.md`, `.github/copilot-instructions.md` y sus settings. Copilot CLI no los carga solo para carpetas fuera del proyecto actual.
2. **Solo lectura**: puede leer y analizar, pero no modificar.
3. **Pregunta antes de cambiarlo**: si llega a la conclusión de que hay que tocar algo, te lo explica y te pide permiso. Si aceptas, ejecuta `python3 ~/.copilot/scripts-tools/internal/workspace.py unlock <proyecto>` (te sale el aviso de permiso) y a partir de ahí trabaja allí con normalidad durante esa sesión, siempre con las reglas de ese proyecto. Si te niegas, no toca nada y te da un resumen de los cambios que proponía (qué archivos, qué cambia en cada uno y por qué), para que los apliques tú o se los pidas más tarde en una sesión de ese proyecto.

La regla 2 la hace cumplir el hook `guard` para las herramientas de edición. Los comandos de shell no los controla, así que ahí depende de que Copilot siga la regla. Si abres Copilot en una carpeta raíz, todo lo que hay dentro cuenta como proyecto actual. `internal/workspace.py lock <proyecto>` lo vuelve a dejar en solo lectura. Los desbloqueos duran solo esa sesión y se guardan en `~/.copilot/workspace-sessions/`. Las instancias de los sistemas instalados son la excepción: no son otros proyectos y `guard` no las bloquea.

Con GitHub, Copilot puede ver si tu copia local está desactualizada (`git fetch` y comparar con la rama remota), leer la versión remota en vez de la local (`git show origin/<rama>:<archivo>`) o, si el repo no está clonado, consultarlo con `gh` o con un clon temporal en el scratchpad. Nunca hace push.

## 🧩 Sistemas instalables

Funcionalidades opcionales que no se activan al clonar el repo: cada equipo instala las que quiera. Todas son notas de Obsidian (también funcionan como Markdown sin Obsidian), y las crea y las mantiene Copilot cuando se lo pides:

| Sistema | Qué hace |
|---|---|
| `docs` | Vaults de documentación, uno o varios, nuevos o ya existentes. Las notas son atómicas (cada una contiene solo lo que sirve a su fin) y llevan metadatos fijos: id, agrupación, descripción, tipo, campos que apuntan a los catálogos (proyectos, tecnologías…), fuentes y fechas de creación, de cambio del contenido y de cambio de los metadatos. Viven en `Docs/`, en carpetas (agrupaciones) que tienen cada una su índice `index_docs_g_<n>.md`, con la lista de lo que contienen y la descripción de cada cosa. Copilot lee por niveles: índice, metadatos y, solo si hace falta, la nota. Lee sin preguntar; para crear o cambiar una nota te explica qué va a hacer y te pide permiso, y escribe en el idioma que elegiste al instalar. Un script (`docs.py`) pone los ids, las fechas y los índices, mueve o renombra notas y agrupaciones enteras (y une dos agrupaciones) sin romper enlaces, y te avisa de lo que está incompleto. Si editas una nota a mano (en Obsidian), Copilot lo detecta, mira solo qué cambió y revisa si hay que tocar sus metadatos, atomizar algo o moverla, antes de darla por revisada; su fecha de cambio queda con la de tu edición. Mientras no la revise, `docs.py` no deja cambiarla, para que tu edición no pase desapercibida. |
| `tasks` | Una nota por tarea, con su carpeta de recursos y la copia de la tarea remota (Jira u otra). Tiene una descripción de una línea, prioridad, estado y su razón, contactos, proyectos, fechas (con hora, salvo la de entrega) y relaciones (tarea padre, dependencias y relacionadas). Los cambios de estado se validan contra el flujo que elijas (libre, simple, kanban o uno propio, con su diagrama) y quedan en un historial. "Crea una tarea" pregunta lo que falta. "Vamos con la T-0012" (`/tasks:open`) la carga y la mantiene al día mientras trabajáis: checklist, resumen técnico por áreas (hecho y pendiente), estados y tareas relacionadas. Si en la carpeta de la tarea hay documentos de diseño con sus propios pasos (por ejemplo, un evolutivo de `/evolve-process-flow`), te cuenta por dónde van y la nota los enlaza en vez de copiar sus pasos. Al empezar una sesión en un proyecto de código, Copilot ve sus tareas abiertas. Si editas una tarea a mano en Obsidian, se acepta sola si es válida (las fechas y los alias se ajustan); solo te pregunta si cambiaste el estado sin su línea de historial (y lo apunta con `set-status --record`) o si pusiste un valor que no vale. |
| `logbook` | Una nota por día: lo que hay que hacer hoy, las microtareas que surgen, un diario con hora y el cierre del día, con lo pendiente y su razón. Lo pendiente pasa solo al día siguiente. Enlaza las tareas trabajadas cada día, y también proyectos y contactos sin tarea (una reunión, una llamada: `--project`, `--contact`), y convierte en tarea una microtarea que crece. "Abre la bitácora de hoy" (`/logbook:today`) y "cierra el día" (`/logbook:close`). |

**Catálogos compartidos**: listas centralizadas de valores que se repiten en notas de varios sistemas (proyectos, tecnologías, contactos, y los que hagan falta, como clientes). Cada catálogo es una carpeta de `Catálogo/` con una nota por término y su índice. Cada término tiene id, descripción, alias (otras formas de escribirlo, como «JS» para JavaScript, que se resuelven al término) y fechas. Las notas de docs y las tareas los enlazan desde sus propiedades, y renombrar un término (`notes.py catalog rename`) cambia todos sus enlaces y deja el nombre viejo como alias. Un proyecto guarda su repo pero ninguna ruta, porque las rutas cambian en cada equipo y el vault se comparte: el proyecto en el que abres Copilot se reconoce por su repo o por el nombre de su carpeta, y las rutas siguen en el workspace de cada equipo. Así el contexto de sesión te enseña las tareas y el número de notas de docs de ese proyecto, o te ofrece crear su término si no lo tiene. Si editas un término a mano, Copilot lo revisa como las notas. Para compartirlos, docs, tasks y logbook van en el mismo vault: cada uno en sus carpetas, con un solo git.

**Instalar, actualizar o quitar uno**: pídeselo a Copilot ("instala el sistema de tareas") o usa `/install-update-systems`. La skill te pregunta lo que necesita (dónde va la carpeta, idioma de las notas, quién lleva el historial, y en tareas las prioridades, los tipos, las áreas y el flujo de estados), con valores por defecto que puedes aceptar sin más. Te enseña el plan y lo aplica cuando le das el OK. Los tres sistemas conviene instalarlos en la misma carpeta para que se enlacen y compartan los catálogos; tienen que usar las mismas opciones de historial y de zona horaria. Las opciones se pueden cambiar más tarde, salvo el idioma. `check_copilot_config` te dice qué sistemas hay, cuáles tienes y si tienen algo pendiente.

**Cómo funciona**: cada sistema tiene dos partes.

- **La lógica** (skills, hooks y plantillas) es un plugin de Copilot CLI en `~/.copilot/systems/<id>`. Se carga directamente desde el repo, así que se actualiza sola con cada `git pull`.
- **La instancia** son tus notas, en la carpeta que elijas fuera de `~/.copilot`. Guarda su idioma, sus opciones y la versión de sus datos. Si una versión nueva del sistema cambia algo que afecta a las notas (una plantilla, un campo, la estructura), trae una migración, y la skill te guía para aplicarla.

Más detalles:

- **Dónde se activa**: cada plugin se carga con su `--plugin-dir` (`~/.copilot/systems-enabled/<id>`), que pasan `copilot_setup` y el alias `copilot` (paso 6 de la instalación). En la extensión de VS Code no están activos.
- **Compartidos con Claude Code**: la rama `claude-code` (`~/.claude`) tiene los mismos sistemas y usa las mismas instancias. Si ya instalaste un sistema desde Claude Code, al instalarlo aquí se adopta la misma carpeta y se conservan su idioma, sus opciones y sus reglas. La versión de cada sistema tiene que ser la misma en las dos ramas. Por eso las instancias siguen guardando su configuración en `.claude/` y el historial se sigue llamando `claude-commits`.
- **Permisos**: cada sistema declara los suyos, y se escriben en `settings.machine.json` para la carpeta de la instancia (o solo para sus carpetas, si el sistema las declara en `edit_paths`; los aplican el alias y el hook de permisos). En `docs`, leer no pregunta y editar sí, pero solo en `Docs/` y `Catálogo/`. En `tasks` y `logbook`, ninguna de las dos cosas pregunta, porque Copilot las actualiza mientras trabajáis. El hook `guard` no trata las instancias como otros proyectos, así que Copilot puede trabajar en ellas desde cualquier sesión.
- **Enlaces**: en todos los sistemas y en las skills, los enlaces del cuerpo de las notas son Markdown estándar con la ruta relativa a la nota y los espacios como `%20` (`[texto](../Carpeta/Nombre%20de%20nota.md)`), nunca `[[wikilinks]]`. Al crear un vault, y al migrar uno existente, su Obsidian se configura para crear los enlaces igual (`useMarkdownLinks` y `newLinkFormat: relative`). Las migraciones convierten los wikilinks que ya hubiera en el cuerpo de las notas. La única excepción son las propiedades, que van como `[[Nota]]` porque es lo único que Obsidian reconoce ahí como enlace. Entre vaults distintos el enlace es `obsidian://`, porque Obsidian no abre rutas fuera del vault.
- **Historial**: al instalar eliges quién lleva el git de las notas.
  - `claude-commits`: Copilot hace un commit local tras cada cambio y nunca hace push.
  - `obsidian-git`: lo hace el plugin Obsidian Git.
  - `manual`: lo llevas tú.
- **Fechas y zona horaria**: todas las fechas de las notas se escriben en la zona del vault (opción `timezone`, por defecto la del equipo donde lo instalas, por ejemplo `Europe/Madrid`), sea cual sea la del equipo que escribe. Así un WSL o un servidor en UTC ponen la misma hora que tu portátil.
- **Varios equipos**: la versión revisada de cada nota se guarda en el vault (`.claude/note-hashes.txt`, la huella git de cada archivo) y viaja con su git. Lo que revisaste en un equipo no vuelve a salir en otro tras un pull, y un archivo al que solo le cambió la fecha (OneDrive, Syncthing) no se da por editado. El `.gitattributes` del vault fija los finales de línea (`eol=lf`) y une sin conflicto ese archivo cuando dos equipos revisan a la vez (`merge=union`).
- **WSL con el vault en Windows** (`/mnt/c/...`): los scripts funcionan, con estas precauciones:
  - es más lento que en el disco de Linux;
  - usa git desde un solo lado (WSL o Windows), no desde los dos;
  - renombrar una nota cambiando solo mayúsculas funciona, aunque ese disco no las distinga;
  - no abras Copilot a la vez en Windows y en WSL sobre el mismo vault.
- **Formato de un sistema** (manifiesto, instancias, migraciones) y cómo crear uno nuevo: [`systems/README.md`](systems/README.md).

## Statusline

Copilot CLI le pasa a `statusline.sh` un JSON con el estado de la sesión. El lanzador ejecuta `statusline.py` (solo usa la librería estándar de Python), que combina el modelo y contexto de ese JSON con el modo de la sesión y la cuota global de GitHub:

```
[gpt-6.1-sol · medium] | 🧭 modo: interactive | 📊 ctx: 34% | 🎯 plan: 19.8% · 990 / 5000 créditos | ⏳ reinicio: 01/01 01:00 (en 28d 9h)
```

| Campo | Qué muestra |
|---|---|
| Modelo y effort | nombre de la sesión recibido en `model.display_name`, conservando el effort que incluye; si falta el nombre, usa `model.id` |
| `🧭 modo` | modo del agente: `interactive`, `plan` o `autopilot`. El JSON no lo trae, así que se lee del último `session.mode_changed` o `assistant.turn_start` del final del transcript de la sesión (`transcript_path`); antes del primer evento usa `--mode`/`--plan`/`--autopilot` del proceso `copilot`, después `defaultMode` de `settings.json` y, si no hay nada, `interactive` |
| `📊 ctx` | porcentaje de la ventana de contexto usado; a partir del 50% la calidad empieza a bajar |
| `🎯 plan` | porcentaje consumido y créditos gastados / límite del periodo de toda la cuenta, no de esta sesión |
| `⏳ reinicio` | fecha y hora local de reinicio comunicadas por GitHub y tiempo restante |

El script consulta `https://api.github.com/copilot_internal/user`, una API interna no documentada que podría cambiar. Usa la cuenta activa y su credencial de `~/.copilot/config.json`, nunca la cuenta de `gh`, que puede ser distinta. La credencial solo se envía a la API de GitHub, no se imprime ni se guarda en la caché. Si la credencial no está disponible en ese archivo, la cuota se muestra como no disponible.

La respuesta se guarda durante cinco minutos en `${XDG_CACHE_HOME:-~/.cache}/copilot-statusline/`, separada por cuenta y sin credenciales. Si falla la red, se indica que son datos en caché y se espera un minuto antes de reintentar. No se muestran cifras del periodo anterior tras su reinicio. El contexto se sigue mostrando aunque no se pueda consultar la cuota. Los planes antiguos se etiquetan como solicitudes premium, no como créditos; una cuota ilimitada se indica como tal.

`settings.json` activa la barra personalizada y desactiva los indicadores duplicados de contexto, cuota y consumo de sesión. El script incluye el modelo al principio para que siga visible aunque no aparezca el indicador nativo. Para inspeccionar el JSON de entrada, arranca con `COPILOT_STATUSLINE_DEBUG=1 copilot`: se guarda en `~/.copilot/statusline-input.json` (no se versiona). `/statusline` permite elegir qué elementos se ven en el pie.

## Skills

Copilot las carga por su cuenta cuando la tarea encaja con su descripción. También puedes invocarlas a mano con `/<nombre>`.

| Skill | Qué hace |
|---|---|
| `/analyze-process-flow` | Analiza de punta a punta cómo funciona un proceso, función, endpoint o job a través de todos los proyectos que intervienen (fronts, backs, bases de datos, configuración, jobs, colas) y lo deja en un documento: un resumen con la tabla de secuencias y el ciclo del proceso contado como un tour, en el orden en que se ejecuta, con dónde está cada pieza de código y solo el código imprescindible justo donde se menciona. Antes de escribir te enseña el esqueleto para que corrijas el alcance. Si falta evidencia que pueda cambiar una conclusión, te pide la pieza concreta y el entorno; solo cierra con ese punto sin verificar si estás de acuerdo. Un análisis normal va al vault de documentación. Si es el paso previo a un evolutivo, va a la carpeta de su tarea y muestra también el código crítico para el cambio. |
| `/copilot-config-guide` | Para preguntar sobre esta configuración desde cualquier proyecto: qué hace un comando de `scripts-tools` y con qué parámetros, por qué Copilot se comporta de cierta forma, dónde se configura algo o qué falta en el equipo. Le indica a Copilot dónde mirar en cada caso (el README, `copilot_tools`, el código del script, `permissions.json`, los hooks, las skills, `check_copilot_config --no-fetch`…) y le prohíbe ejecutar comandos con efectos (abrir menús, arrancar Copilot, abrir el navegador) solo para averiguarlo. `~/.copilot` lo trata como otro proyecto, en solo lectura: si la respuesta implica un cambio, te propone hacerlo en una sesión abierta en `~/.copilot`. |
| `/coding-rules` | Mi forma de programar: nombres en inglés (en código legado en español se respeta el nombre original: `calcularNominaWithRetry`), una responsabilidad por función, una función orquestadora que controla la secuencia en vez de encadenar llamadas, errores que se lanzan y decide el orquestador (no `null` como señal de fallo), comentarios por función, tipado, y cuándo y cómo crear clases y elegir su visibilidad. |
| `/estimate-task-time` | Calcula cuánto puedes tardar en una tarea que hagas con Copilot, a partir de lo que le cuentes, de una nota de tarea (ruta o URL `obsidian://`) o de las dos cosas. Si ya has hecho un análisis mínimo de la tarea, pesa más que la descripción. Mira el código del proyecto para dimensionar el trabajo y, si los tienes instalados, los sistemas de tareas, bitácora y documentación (tareas relacionadas, lo que tienes en curso, cuánto tardaste en cosas parecidas). Estima por fases: tu análisis previo, la implementación (lo que más acorta trabajar con Copilot, sin pasarse), las pruebas y el cierre, y suma un margen cómodo según la incertidumbre. Te da la cifra con margen, el desglose y un resumen de por qué. No modifica nada. |
| `/evolve-process-flow` | Diseña contigo un evolutivo (un cambio sobre un proceso que ya existe) a partir de su análisis y después lo aplica. El documento empieza con una tabla de alcance por componente: código, configuración, BD y consultas, con columnas adaptables si hay otros cambios. La tabla empieza como provisional y se valida al cerrar el diseño. Recorre el proceso secuencia a secuencia y decide contigo qué se modifica, reemplaza, añade o elimina y por qué. Antes de escribir nada te enseña el texto exacto, y nada se da por decidido sin tu OK. Mientras diseña detecta los procesos periféricos que el cambio puede afectar, y al final te presenta solo los que de verdad se ven afectados. Deja en la carpeta de la tarea el documento del evolutivo, los pasos para aplicarlo (quién hace cada uno y dónde te espera a ti), un registro de los cambios de configuración, BD y despliegues con cómo estaban, cómo quedan y cómo revertirlos, y una memoria para retomarlo en otra sesión. La nota de la tarea queda como panel: hitos y enlaces a esos documentos, sin copiar el diseño ni los pasos. Al aplicarlo prueba todo lo que puede y te enseña qué ha probado. |
| `/generate-claude-md-code-project` | Analiza un repo sin modificarlo y genera o actualiza su `CLAUDE.md` con una plantilla fija (stack con versiones, estructura, dónde va el código nuevo, comandos, convenciones, tests, qué no tocar). Pregunta lo que no puede verificar antes de escribir. Copilot lee `CLAUDE.md` como instrucciones del proyecto, así que el mismo archivo sirve para Copilot y para Claude Code. |
| `/git-usage-rules` | Cómo usa Copilot git según el nivel de permiso. Los comandos en `allow` los ejecuta directamente. Antes de uno en `ask` explica qué comando es, por qué lo necesita, qué va a cambiar y si se puede deshacer. Con uno en `deny` no lo intenta ni busca rodeos: te explica qué haría falta y por qué está bloqueado, y te da el comando para ejecutarlo tú con `! <comando>`. Única excepción: en las instancias de sistemas en las que elegiste que Copilot lleve el historial (`claude-commits`), guarda cada cambio con un commit local sin preguntar, siempre con `systems.py snapshot` y nunca con push. En todos los commits, tags y PR el único autor eres tú: nunca añade `Co-Authored-By` ni menciones a Copilot, ni usa `--author`. |
| `/install-update-copilot-config` | Instala, completa o actualiza esta configuración en el equipo. Ejecuta `check_copilot_config`, te enseña qué falta o qué hay nuevo en `origin` y te guía para arreglar cada punto (dependencias, `git pull`, `venv`, comandos, statusline, acceso base, alias `copilot` y sistemas). Si el `git pull` trae cambios en sistemas que tienes instalados, sigue con `install-update-systems`. |
| `/install-update-systems` | Instala, actualiza, repara o quita los [sistemas instalables](#-sistemas-instalables). Te pregunta dónde va la instancia (carpeta nueva, una existente o el vault de otro sistema) y cada opción del sistema con su valor por defecto, y te enseña el plan antes de aplicarlo. Al actualizar, te explica cada migración, guarda un punto de vuelta atrás y la aplica cuando le das el OK. Nunca borra notas. |

Copilot las encuentra en `~/.copilot/skills/` (las personales) y en las carpetas de los plugins. `/skills` las lista en una sesión, y `copilot skill list` desde la terminal.

Para añadir una skill: crea `skills/<nombre>/SKILL.md` con un frontmatter `name` y `description`. La descripción es lo que Copilot usa para decidir cuándo cargarla, así que tiene que decir claramente cuándo aplica.

## `scripts-tools`: comandos de terminal

| Comando | Qué hace |
|---|---|
| `copilot_setup <modo>` | Arranca Copilot con un perfil (ver arriba). |
| `copilot_tools` | Lista los comandos de `scripts-tools`: si están instalados, qué hacen y cómo se usan. En una terminal abre una lista para elegir uno con las flechas (o escribiendo para filtrar) y ver su ayuda completa, y vuelve a la lista hasta elegir `Exit`. Fuera de una terminal (por ejemplo cuando lo ejecuta Copilot) o con `--list`, imprime la tabla. `copilot_tools <comando>` muestra directamente la ayuda completa (su docstring y, si usa argparse, su `--help`), también de una utilidad interna. `--internal` lista las [utilidades internas](#utilidades-internas-scripts-toolsinternal). `--json` para la salida en JSON y `--check` para comprobar que todos tienen docstring. Lee los scripts sin ejecutarlos. No depende de la shell. |
| `check_copilot_config` | Revisa la instalación sin cambiar nada: dependencias del sistema (`code` y `gh` opcionales), estado del repo y commits nuevos en `origin` (hace `git fetch`; `--no-fetch` para evitarlo), `venv` y `requirements`, comandos enlazados y documentados, `PATH`, statusline, `settings.machine.json`, `permissions.json`, `hooks/global.json`, workspace, alias `copilot` y sistemas (cuáles hay, cuáles tienes instalados, si su plugin está activo y si sus notas tienen migraciones pendientes). Por cada fallo indica cómo arreglarlo. `--json` saca el resultado para la skill. Termina con código 1 si falta algo. Solo usa la librería estándar, así que funciona aunque no exista el `venv`. |
| `manage_permission_directories_copilot` | Muestra los directorios por nivel de permiso y permite añadirlos, editarlos y eliminarlos en `settings.machine.json`. `list` solo los muestra; `set-base-access full\|project` fija el acceso base del equipo. |
| `manage_workspace_copilot` | Menú guiado para ver y editar las carpetas de proyectos, tu usuario de GitHub y los repos asociados. También lista los proyectos con su estado respecto al remoto (ver [Proyectos y GitHub](#proyectos-y-github-manage_workspace_copilot)). Los hooks y el desbloqueo de otros proyectos están en `internal/workspace.py`. |
| `code_copilot` | Abre `~/.copilot` en VS Code. Necesita la CLI `code`. |
| `support_tools_copilot` | Abre en el navegador el corrector de inglés y Google Translate. Usa `xdg-open` en Linux y `cmd.exe` en WSL (lo detecta solo). |
| `hello_world_copilot` | Prueba de que la instalación funciona. |

### Utilidades internas: `scripts-tools/internal`

Son los scripts que solo usan Copilot, los hooks y las skills de los sistemas. No se enlazan en `~/.local/bin`: Copilot los llama por su ruta (`python3 ~/.copilot/scripts-tools/internal/<nombre>.py`). Puedes ver su ayuda con `copilot_tools --internal` y `copilot_tools <nombre>`.

| Utilidad | Qué hace |
|---|---|
| `workspace.py` | Los hooks del workspace (`context` con el primer mensaje de la sesión, `guard` antes de cada edición) y `unlock`/`lock`, que dan o quitan a Copilot permiso para editar otro proyecto durante la sesión. `unlock` siempre te pide permiso. |
| `toolbox.py` | `context`: el hook que le pasa a Copilot con el primer mensaje de la sesión la lista de comandos, skills propias y sistemas, para que te los recomiende cuando encajen. |
| `permissions.py` | Las reglas de `permissions.json` y `settings.machine.json`: `guard` (el hook `PreToolUse` que aplica `deny` y `ask`), `flags` (lo que se pasa a Copilot como `--allow-tool`, `--deny-tool` y `--add-dir`) y `check <herramienta> <comando o ruta>` para probar una regla. |
| `launch.py` | Lo que ejecuta el alias `copilot`: arranca Copilot con los plugins de los sistemas y los flags de permisos delante de tus argumentos. `--print-args` enseña la línea sin arrancarlo. |
| `systems.py` | Instala, actualiza y desinstala los sistemas: `list`, `status`, `install` y `uninstall` (con `--dry-run`), `enable`, `migrate`, `mark-migrated`, `snapshot` (el commit local de una instancia) y `context` (el hook de cada sistema). Lo usa la skill `install-update-systems`. |
| `notes.py` | `meta`: los metadatos de una nota o de las notas de una carpeta, sin cargar el cuerpo, y la línea donde empieza el cuerpo. Es la herramienta de la regla «metadatos antes que la nota» del `copilot-instructions.md` global y sirve para cualquier nota Markdown. Filtra por el valor de un campo (`--where`) o por un término de los catálogos (`--term`): por ejemplo, todo lo de un proyecto en docs, tareas y bitácora, con sus alias. `catalog`: lista, crea, cambia (descripción y alias), renombra y revisa los catálogos compartidos del vault; `catalog current` dice qué término es el proyecto de código en el que estás (por su repo o el nombre de su carpeta), y `catalog add --from <carpeta>` crea el de un proyecto con su repo. |

### Añadir un comando nuevo

Primero decide dónde va. Si lo vas a ejecutar tú en una terminal, es un comando y va en `tools/`. Si solo lo usan Copilot, un hook o una skill, es una utilidad interna y va en `internal/`. Las utilidades internas no se enlazan, solo usan la librería estándar y cargan los módulos compartidos añadiendo `tools/` a `sys.path`. Si un script mezcla las dos cosas, la lógica común va en un módulo `tools/_<tema>.py`.

1. Crea `scripts-tools/tools/<nombre>.py` (o `internal/<nombre>.py`) con el mismo encabezado que los demás: el shebang y el bloque que relanza el script con el Python del `venv`. Justo después, una docstring en español con un resumen de una frase y un bloque `Uso:` con sus parámetros: es la ayuda que muestra `copilot_tools`. Los comentarios del script también van en español.
2. Para lo que imprime, usa `_style` (`import _style as style`): títulos, secciones, símbolos de estado, tablas alineadas, mensajes de éxito y de error. Así todos los comandos se ven igual. Si una línea no cabe en la terminal, continúa en la siguiente alineada con su columna (las rutas se parten por las `/`), así que nunca se corta contenido. Los colores se apagan solos cuando la salida no va a una terminal (tuberías, `--json`, hooks) o si defines `NO_COLOR`; con `FORCE_COLOR` se fuerzan. Los archivos que empiezan por `_` no se instalan como comandos.
3. Si necesita librerías nuevas, instálalas con el `venv` activado y actualiza la lista: `pip freeze > requirements.txt`.
4. Vuelve a ejecutar `python3 ~/.copilot/scripts-tools/install.py`. El comando queda disponible como `<nombre>`, sin `.py`.

---

# 💡 Recomendaciones de uso

## Escribir en inglés

Los tokenizers con los que se procesan los textos que mandamos a la IA están entrenados sobre todo en inglés, así que un texto en inglés ocupa menos tokens que el mismo texto en español o en chino: es más eficiente y más barato.

Para practicar y escribir mejor (`support_tools_copilot` abre ambos):

1. Pasar el mensaje por un corrector de inglés antes de enviarlo: [ZeroGPT Grammar Checker](https://www.zerogpt.com/grammar-checker).
2. Usar el traductor para encontrar las palabras que faltan o comprobar que lo escrito tiene sentido: [Google Translate](https://translate.google.com/?hl=es&sl=en&tl=es&op=translate).

## Tareas concisas, marcadas y acotadas

Cuando una tarea crece, ya sea en número de mensajes o en el tamaño de la respuesta y de las acciones que tiene que hacer Copilot, la efectividad y la claridad se diluyen.

- **Conversaciones largas**: Copilot tiende a tener más en cuenta el primer y el último mensaje y diluye lo del medio. Además, cuanto más contexto ocupa la conversación, más baja la eficacia, sobre todo a partir del 50% (lo verás en `📊 ctx` de la statusline).
- **Textos muy largos o tareas que exigen revisar mucho código**: pasa lo mismo. Un refactor que implique leer 50 000 líneas pierde control. Funciona mejor cuando conoces la mayor parte de la tarea y le dejas marcado el camino. No se trata de invertir una hora haciéndola tú, sino diez minutos en un buen prompt para que la haga Copilot.
- **Respuestas muy largas con muchas acciones**: aumenta el riesgo de que alucine o haga cosas no planeadas; siguiendo con el ejemplo, que toque funciones que le dijiste que no tocara.

En conclusión:

1. Un chat, una tarea concreta.
2. Sé claro y conciso con lo que tiene que hacer.
3. Que la ejecución siga la misma filosofía de simpleza y concisión, para tener más control y eficiencia.
4. El primer prompt es el que más importa: dale desde el principio las skills y el contexto que necesita la tarea.

---

# 📝 Ideas pendientes

- Que Copilot me recuerde escribir en inglés antes de seguir gastando tokens en una conversación.
- Que las respuestas sean en inglés (ahora las instrucciones globales piden español).
- Un aviso si alguna skill o configuración está en un idioma que no sea inglés.
- Mantener la integración de cuota de `statusline.py` si cambia la API interna de GitHub (ver [Statusline](#statusline)).
- Una alerta visual en la statusline al llegar al 50% de contexto.
