# Introducion

La finalidad de los **scripts-tools** es el poder hacer acciones referentes a Copilot CLI que con promts no se pueden o sobre configuraciones rapidas.

Son los mismos scripts que los de la rama `claude-code` (`~/.claude/scripts-tools`), adaptados a Copilot. Los comandos llevan otro nombre (`copilot_tools`, `manage_workspace_copilot`…) para que los de las dos ramas convivan en `~/.local/bin`.

# Instalacion

1. Instala python en tu sistema.

2. Crea un entorno virtual en tu `scripts-tools` con `python3 -m venv venv`.

3. Activa el entorno virtual `source ./venv/bin/activate`.

4. Instala las dependencias `pip install -r requirements.txt`

  - Si haces tus modificaciones y necesitas referscar la lista de dependencis usa `pip freeze > requirements.txt`

5. Los scripts reales viven en `~/.copilot/scripts-tools/tools`. Ejecuta el instalador para crear enlaces simbolicos hacia ellos en `~/.local/bin` (que ya deberia estar en tu `PATH`):
  ```bash
  python3 ~/.copilot/scripts-tools/install.py
  ```
  Esto le da permisos de ejecucion a cada script de `tools/` y crea un symlink por script (sin la extension `.py`) en `~/.local/bin`.

6. Ya puedes disfrutar de tus comandos.

7. Prueba `hello_world_copilot`.

8. Comprueba toda la instalación con `check_copilot_config`: te dice qué falta y cómo arreglarlo.

Para ver qué comandos hay, cuáles están instalados y cómo se usa cada uno, ejecuta `copilot_tools`: en una terminal abre una lista para elegir un comando con las flechas y ver su ayuda completa (`copilot_tools --list` imprime solo la tabla y `copilot_tools <comando>` va directo a la ayuda de uno). Esa ayuda sale de la docstring de cada script, así que al crear o cambiar un script hay que mantenerla al día.

Los comandos disponibles y lo que hace cada uno también están en el [README principal](../README.md#scripts-tools-comandos-de-terminal).

Hay dos carpetas de scripts:

- `tools/`: los comandos para ti, los que enlaza `install.py`. Los archivos que empiezan por `_` son módulos compartidos y no se enlazan.
- `internal/`: utilidades que solo usan Copilot, los hooks, el alias `copilot` (`launch.py`) y las skills de los sistemas instalables. No se enlazan en el PATH: se llaman por su ruta. `copilot_tools --internal` te enseña cuáles son y qué hace cada una.

## Desinstalar

Para quitar los enlaces simbolicos creados por `install.py`:
```bash
python3 ~/.copilot/scripts-tools/uninstall.py
```
Esto solo elimina los symlinks en `~/.local/bin` que apuntan a `~/.copilot/scripts-tools/tools`; no toca los scripts originales.