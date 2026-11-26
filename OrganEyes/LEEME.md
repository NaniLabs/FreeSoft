# OrganEyes

OrganEyes organiza archivos sueltos en Windows. Permite revisar los movimientos, elegir un perfil y ordenar sin sobrescribir archivos existentes. Utiliza la biblioteca estándar de Python.

## Funciones

- **Manual:** seleccionar cualquier carpeta, simular y filtrar movimientos, organizar y deshacer la última organización registrada.
- **Automático:** elegir carpetas y perfiles y activar el inicio de Windows (`--run-auto`); mantener Shift durante la ventana configurada cancela una ejecución.
- **Reglas:** crear, duplicar, importar y exportar perfiles; editar y ordenar reglas y probar un nombre según el contexto de carpeta.
- **Temporal:** elegir una ruta, revisar elementos y seleccionar papelera o eliminación permanente, antigüedad y nombres a conservar.
- **Ajustes:** español/inglés, tema claro/oscuro, demora, notificaciones y prioridad de inicio.

## Instalación

En Windows, ejecutá `OrganEyes.exe` si disponés de una versión compilada, o ejecutá el código con Python 3.12 o superior:

```powershell
python .\OrganEyes.py
```

No requiere paquetes externos. Consultá el [manual en español](Manual%20-%20OrganEyes.md) o el [manual en inglés](Manual%20US%20-%20OrganEyes.md).

## Línea de comandos

| Opción | Función |
| --- | --- |
| `--run-auto` | Procesa las carpetas configuradas y la limpieza temporal si está habilitada. |
| `--clean-temp-only` | Ejecuta solo la limpieza temporal configurada, aunque esté desactivada para el inicio. |
| `--dry-run` | Muestra una simulación sin mover ni eliminar elementos. |
| `--config RUTA` | Usa otro archivo de configuración. |
| `--notify` | Muestra una notificación de la ejecución por línea de comandos. |
| `--version` | Muestra la versión del código. |

## Configuración y perfiles

La configuración predeterminada está en `%APPDATA%\OrganEyes\config.json`. La versión 2 guarda `folders`, `temp_cleanup`, `startup`, `ui` y `profiles`. Ejemplo:

```json
{
  "config_version": 2,
  "folders": [{"path": "C:\\Users\\Ejemplo\\Downloads", "profile": "Trabajo"}],
  "temp_cleanup": {"enabled": false, "path": "C:\\Temp", "mode": "recycle_bin", "older_than_days": 7, "keep_names": ["desktop.ini"]},
  "startup": {"enabled": false, "shift_cancel_seconds": 5, "notifications": true, "low_priority": true, "run_delay_seconds": 0},
  "ui": {"language": "es", "theme": "claro"},
  "profiles": {"Trabajo": {"fallback": "Otros", "rules": [{"name": "Informes", "destination": "Informes", "extensions": [".pdf"], "keywords": [], "prefixes": [], "folder_types": ["documents"]}]}}
}
```

Un perfil exportado contiene `name`, `fallback` y `rules`. Cada regla acepta listas de `extensions`, `keywords`, `prefixes`, `folder_types` y `aliases` opcionales. Una lista vacía de tipos abarca todos los contextos. Se usa la primera regla que coincida por extensión, palabra o prefijo; el contexto se infiere del nombre de la carpeta. Guardá antes de exportar.

## Seguridad

Solo se examina el primer nivel de la carpeta elegida. Se omiten archivos ocultos o de sistema, accesos directos y descargas incompletas. No se sobrescriben nombres existentes. Deshacer usa el registro de la última organización y omite conflictos; no sustituye una copia de seguridad. La limpieza temporal puede borrar permanentemente: revisá ruta y simulación y mantené copias. Las rutas protegidas se rechazan. La papelera depende de Windows.

## Preguntas frecuentes

**¿Por qué un archivo va a Otros?** Ninguna regla anterior coincide con su extensión, nombre y contexto. Probalo en Reglas y revisá el orden.

**¿Por qué se omitió un archivo?** Puede estar oculto, protegido, ser un acceso directo, una descarga incompleta o estar dentro de una subcarpeta.

**¿Se puede deshacer la limpieza?** Deshacer solo corresponde a la última organización. Los elementos enviados a la papelera pueden recuperarse desde Windows; la eliminación permanente no se deshace desde OrganEyes.

**¿Cómo detengo el inicio automático?** Desactivalo en Automático o mantené Shift durante la ventana de cancelación para omitir una ejecución.
