from __future__ import annotations

"""OrganEyes desktop organizer built with the Python standard library."""

import argparse
import ctypes
import json
import locale
import tempfile
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import webbrowser
from collections import Counter
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import copy


# Core organization rules.
APP_VERSION = "2.0.0"
NOMBRE_APP = "OrganEyes"
MARCA_APP = "NaniLabs · Rama FreeSoft"
VENTANA_CANCELACION_SEGUNDOS = 5
MOSTRAR_NOTIFICACIONES_AUTOMATICAS = True

# Persistent app data.
APPDATA_DIR = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
CONFIG_DIR = APPDATA_DIR / "OrganEyes"
CONFIG_PATH = CONFIG_DIR / "config.json"
STARTUP_DIR = APPDATA_DIR / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
STARTUP_BAT = STARTUP_DIR / "OrganEyes.bat"
STARTUP_VBS = STARTUP_DIR / "OrganEyes.vbs"
CARPETAS_SUGERIDAS_USUARIO = ("Downloads", "Descargas")


def nombre_destino_disponible(carpeta_destino: Path, nombre_archivo: str) -> Path:
    """Evita sobreescribir archivos con el mismo nombre."""
    destino = carpeta_destino / nombre_archivo
    if not destino.exists():
        return destino

    stem = Path(nombre_archivo).stem
    suffix = Path(nombre_archivo).suffix
    numero = 1

    while True:
        candidato = carpeta_destino / f"{stem} ({numero}){suffix}"
        if not candidato.exists():
            return candidato
        numero += 1


def debe_ignorar_archivo(archivo: Path) -> bool:
    """Protege archivos especiales, temporales, enlaces y elementos ocultos."""
    try:
        if archivo.is_symlink() or not archivo.is_file():
            return True
        nombre = archivo.name.lower()
        if (
            nombre.startswith((".", "~$"))
            or nombre in {"thumbs.db", ".ds_store"}
            or re.match(r"^desktop(\s*\(\d+\))?\.ini$", nombre)
        ):
            return True
        if archivo.suffix.lower() in {
            ".lnk",
            ".url",
            ".webloc",
            ".tmp",
            ".temp",
            ".crdownload",
            ".part",
            ".parts",
            ".partial",
            ".opdownload",
            ".download",
            ".lock",
            ".lck",
        }:
            return True
        atributos = getattr(os.stat(archivo, follow_symlinks=False), "st_file_attributes", 0)
        return bool(atributos & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))
    except OSError:
        return True


# ---------------------------------------------------------------------------
# Motor de reglas (perfiles de clasificacion editables)
# ---------------------------------------------------------------------------
PERFIL_PREDETERMINADO = "General"
TIPOS_CARPETA = {
    "pictures": {"imagenes", "imágenes", "pictures", "images", "fotos", "photos"},
    "music": {"musica", "música", "music", "audio"},
    "videos": {"videos", "vídeos"},
    "documents": {"documentos", "documents", "docs"},
}
_IMG = ".jpg .jpeg .png .gif .webp .svg .bmp .ico .heic .psd .ai .tiff"
_VID = ".mp4 .mkv .avi .mov .webm .wmv .flv .m4v .srt"
_AUD = ".mp3 .wav .flac .ogg .m4a .aac .wma .opus"
_DOC = ".pdf .doc .docx .xls .xlsx .ppt .pptx .txt .md .csv .odt .rtf .epub .json .xml .yaml .yml .sql"
_ARC = ".zip .rar .7z .tar .gz .bz2 .xz .iso .tgz"
_EXE = ".exe .msi .msix .appx .bat .cmd .ps1 .vbs .reg"


def _regla(nombre, ext="", kw=(), pre=(), tipos=(), alias=()):
    """Construye una regla: coincide si la extension, una palabra clave o un prefijo coinciden."""
    return {
        "name": nombre, "destination": nombre, "extensions": ext.split() if isinstance(ext, str) else list(ext),
        "keywords": list(kw), "prefixes": list(pre), "folder_types": list(tipos), "aliases": list(alias),
    }


def preset_general(idioma: str = "es") -> dict:
    """Perfil generico para cualquier usuario; los nombres de destino dependen del idioma."""
    es = idioma == "es"
    n = (lambda a, b: a if es else b)
    reglas = [
        _regla(n("Capturas de pantalla", "Screenshots"), kw=["screenshot", "captura", "screen shot", "recorte", "snip"], tipos=["pictures"]),
        _regla(n("Fotos", "Photos"), ".jpg .jpeg .heic .raw .cr2 .nef .dng .arw", pre=["img_", "img-", "pxl_", "dsc_", "whatsapp image"], tipos=["pictures"]),
        _regla(n("Diseño", "Design"), ".png .svg .webp .gif .bmp .ico .psd .ai .xcf .fig .tiff .tif", tipos=["pictures"]),
        _regla(n("Grabaciones", "Recordings"), ".m4a .ogg .amr .opus", kw=["record", "grabacion", "grabación", "voz", "voice"], tipos=["music"]),
        _regla(n("Música", "Music"), ".mp3 .wav .flac .aac .wma .mid .midi .aiff", tipos=["music"]),
        _regla(n("Capturas de video", "Captures"), kw=["dvr", "capture", "captura", "replay", "clip", "obs"], tipos=["videos"]),
        _regla("Videos", _VID + " .mpg .mpeg .prproj", tipos=["videos"]),
        _regla(n("Documentos", "Documents"), _DOC + " .doc .odp .ods", tipos=["documents"]),
        _regla(n("Comprimidos", "Archives"), _ARC, tipos=["documents"]),
        _regla(n("Instaladores", "Installers"), _EXE),
        _regla(n("Comprimidos", "Archives"), _ARC),
        _regla(n("Documentos", "Documents"), _DOC),
        _regla(n("Imágenes", "Images"), _IMG),
        _regla("Videos", _VID),
        _regla("Audio", _AUD),
    ]
    return {"fallback": n("Otros", "Other"), "rules": reglas}


def preset_personal() -> dict:
    """Preset del autor (NaniPC): reproduce las reglas originales de OrganEyes 1.x."""
    r = _regla
    reglas = [
        r("Screenshots", kw=["screenshot", "captura", "screen shot", "recorte"], tipos=["pictures"]),
        r("Fotos y Cámara", ".jpg .jpeg .heic .raw .cr2 .nef .dng .arw", pre=["img_", "img-", "whatsapp image", "pxl_", "dsc_"], tipos=["pictures"]),
        r("Diseño e IA", ".png .svg .webp .gif .bmp .ico .psd .ai .xcf .fig .tiff .tif", pre=["chatgpt image"], tipos=["pictures"]),
        r("Locuciones y Grabaciones", ".m4a .ogg .amr .opus", ["record", "elevenlabs", "grabacion", "grabación", "locucion", "locución", "audio", "nota de voz"], tipos=["music"]),
        r("Pistas y Proyectos", ".mp3 .wav .flac .aac .wma .mid .midi .flp .als .aiff", tipos=["music"]),
        r("Captures", kw=["dvr", "capture", "captura", "beamng", "forza", "replay", "clip", "geforce", "obs"], tipos=["videos"]),
        r("Proyectos y Ediciones", ".mp4 .mkv .mov .avi .webm .wmv .flv .m4v .mpg .mpeg .srt .ass .prproj .drp .veg", tipos=["videos"]),
        r("Académico", ".skill", ["uader", "parcial", "final", "catedra", "cátedra", "practica", "práctica", "tp ", "tp_", "tp-", "resumen", "ingenieria", "ingeniería", "calculo", "cálculo", "algebra", "álgebra", "logica", "lógica", "poo"], tipos=["documents"], alias=["Academico"]),
        r("Documentos Personales", ".pdf .doc .docx .odt .rtf .txt .md .xls .xlsx .csv .ppt .pptx .ods .odp .epub", tipos=["documents"], alias=["Documentos personales Nani"]),
        r("Archivos Comprimidos", ".zip .rar .7z .tar .gz .bz2 .xz", tipos=["documents"]),
        r("Instaladores y Programas", _EXE, tipos=["other"]),
        r("Juegos y Mods", ".jar .pck .unity3d .pak .asi .dll .torrent", ["mod", "elamigos", "beamng", "goose", "tldloader"], tipos=["other"]),
        r("Archivos Comprimidos", _ARC, tipos=["other"]),
        r("Documentos", _DOC + " .skill", tipos=["other"]),
        r("Imágenes", ".jpg .jpeg .png .gif .webp .svg .bmp .ico .heic .psd .ai .tiff", tipos=["other"]),
        r("Videos", _VID, tipos=["other"]),
        r("Audio", _AUD, tipos=["other"]),
    ]
    return {"fallback": "Otros", "rules": reglas}


def presets_integrados(idioma: str | None = None) -> dict[str, dict]:
    idioma = idioma or cargar_configuracion()["ui"].get("language", "es")
    return {"General": preset_general(idioma), "Personal (NaniPC)": preset_personal()}


def tipo_carpeta(carpeta: Path) -> str:
    """Clasifica la carpeta por su nombre: pictures, music, videos, documents u other."""
    nombre = carpeta.name.lower()
    for tipo, nombres in TIPOS_CARPETA.items():
        if nombre in nombres:
            return tipo
    return "other"


def obtener_perfil(nombre: str | None) -> dict:
    """Devuelve un perfil por nombre: primero los del usuario, luego los integrados."""
    config = cargar_configuracion()
    usuario = config.get("profiles", {})
    if nombre and isinstance(usuario.get(nombre), dict):
        return usuario[nombre]
    integrados = presets_integrados(config["ui"].get("language", "es"))
    return integrados.get(nombre or PERFIL_PREDETERMINADO) or integrados["General"]


def nombres_de_perfiles() -> list[str]:
    config = cargar_configuracion()
    return list(dict.fromkeys([*presets_integrados(config["ui"].get("language", "es")), *config.get("profiles", {})]))


def perfil_de_carpeta(carpeta: Path) -> str:
    """Perfil configurado para la carpeta (modo automatico) o el predeterminado."""
    try:
        for item in cargar_configuracion()["folders"]:
            if isinstance(item, dict) and Path(item.get("path", "")).expanduser().resolve() == carpeta.resolve():
                return item.get("profile") or PERFIL_PREDETERMINADO
    except OSError:
        pass
    return PERFIL_PREDETERMINADO


def categoria_por_perfil(carpeta: Path, archivo: Path, perfil: dict) -> str:
    """Aplica las reglas del perfil en orden; la primera que coincide gana."""
    tipo, nombre, ext = tipo_carpeta(carpeta), archivo.name.lower(), archivo.suffix.lower()
    for regla in perfil.get("rules", []):
        tipos = regla.get("folder_types") or []
        if tipos and tipo not in tipos:
            continue
        if (
            ext in [e.lower() for e in regla.get("extensions", [])]
            or any(k.lower() in nombre for k in regla.get("keywords", []))
            or any(nombre.startswith(p.lower()) for p in regla.get("prefixes", []))
        ):
            destino = regla.get("destination") or regla.get("name") or perfil.get("fallback", "Otros")
            for alias in regla.get("aliases", []):
                if (carpeta / alias).is_dir():
                    return alias
            return destino
    return perfil.get("fallback", "Otros")


def categoria_archivo(carpeta: Path, archivo: Path, perfil: str | None = None) -> str:
    """Categoria de un archivo segun el perfil indicado (o el de la carpeta/predeterminado)."""
    return categoria_por_perfil(carpeta, archivo, obtener_perfil(perfil or perfil_de_carpeta(carpeta)))


def validar_perfil(data) -> bool:
    """Valida la estructura de un perfil importado."""
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        return False
    for regla in data["rules"]:
        if not isinstance(regla, dict) or not str(regla.get("destination") or regla.get("name") or "").strip():
            return False
        if any(c in str(regla.get("destination", "")) for c in '<>:"/\\|?*'):
            return False
        for clave in ("extensions", "keywords", "prefixes", "folder_types", "aliases"):
            if clave in regla and not (isinstance(regla[clave], list) and all(isinstance(x, str) for x in regla[clave])):
                return False
    return True


def exportar_perfil(nombre: str, ruta: str | Path) -> None:
    Path(ruta).write_text(json.dumps({"name": nombre, **obtener_perfil(nombre)}, indent=2, ensure_ascii=False), encoding="utf-8")


def importar_perfil(ruta: str | Path, nombre: str | None = None) -> str:
    """Importa un perfil JSON a la configuracion. Lanza ValueError si es invalido."""
    data = json.loads(Path(ruta).read_text(encoding="utf-8"))
    if not validar_perfil(data):
        raise ValueError("invalid profile")
    nombre = nombre or str(data.pop("name", "")) or Path(ruta).stem
    data.pop("name", None)
    config = cargar_configuracion()
    config["profiles"][nombre] = {"fallback": data.get("fallback", "Otros"), "rules": data["rules"]}
    guardar_configuracion(config)
    return nombre


# ---------------------------------------------------------------------------
# Textos (ES/EN) para mensajes de la logica: log, notificaciones, errores
# ---------------------------------------------------------------------------
TEXTOS = {
    "es": {
        "temp_summary": "Temporal: {n} elementos ({size} liberados)",
        "temp_empty": "Temporal: ya estaba vacía",
        "organized": "Ordenado: {folder} ({n} archivos)",
        "no_changes": "Sin cambios: {folder}",
        "missing": "No existe: {folder}",
        "nothing": "No se hizo ningún cambio.",
        "invalid_temp": "Ruta temporal no válida o protegida: {path}",
        "undo_done": "Deshecho: {restored} restaurados, {skipped} omitidos",
        "profile": "Perfil",
        "undo": "Deshacer última organización",
        "confirm_organize": "¿Organizar {n} archivo(s) en:\n{folder}?",
        "confirm_title": "Confirmar organización",
    },
    "en": {
        "temp_summary": "Temp: {n} items ({size} freed)",
        "temp_empty": "Temp: already empty",
        "organized": "Organized: {folder} ({n} files)",
        "no_changes": "No changes: {folder}",
        "missing": "Missing: {folder}",
        "nothing": "Nothing was changed.",
        "invalid_temp": "Invalid or protected temp path: {path}",
        "undo_done": "Undone: {restored} restored, {skipped} skipped",
        "profile": "Profile",
        "undo": "Undo last organization",
        "confirm_organize": "Organize {n} file(s) in:\n{folder}?",
        "confirm_title": "Confirm organization",
    },
}


_UI_TEXT = {
    "manual_tab": ("Manual", "Manual"), "auto_tab": ("Automatico", "Automatic"),
    "rules_tab": ("Reglas", "Rules"), "temp_tab": ("Temporal", "Temp cleanup"),
    "settings_tab": ("Ajustes", "Settings"), "assign": ("Asignar perfil", "Assign profile"),
    "theme_light": ("Tema: Claro", "Theme: Light"), "theme_dark": ("Tema: Oscuro", "Theme: Dark"),
    "temp_heading": ("Limpieza temporal", "Temporary cleanup"),
    "temp_explain": ("Revisá los elementos antes de limpiar. Las carpetas protegidas no se pueden seleccionar.", "Review items before cleanup. Protected folders cannot be selected."),
    "temp_enable": ("Limpiar la carpeta temporal automáticamente al iniciar Windows", "Clean the temporary folder automatically on Windows startup"),
    "temp_enable_confirm": ("La limpieza automática puede eliminar archivos permanentemente si elegís ese modo. La papelera permite recuperarlos. ¿Activar?", "Automatic cleanup can permanently delete files in delete mode. The Recycle Bin allows recovery. Enable?"),
    "temp_path": ("Carpeta temporal", "Temporary folder"), "browse": ("Examinar...", "Browse..."),
    "valid_folder": ("Carpeta válida", "Valid folder"), "invalid_folder": ("Ruta inválida o protegida del sistema", "Invalid or protected system path"),
    "temp_mode": ("Modo", "Mode"), "recycle": ("Papelera (recomendado)", "Recycle Bin (recommended)"), "delete": ("Eliminar permanentemente", "Delete permanently"),
    "days": ("Antigüedad en días (0 = todo)", "Age in days (0 = everything)"), "keep": ("Conservar nombres (separados por comas)", "Keep names (comma-separated)"),
    "save_temp": ("Guardar ajustes temporales", "Save Temp Settings"), "preview_temp": ("Previsualizar limpieza", "Preview Cleanup"), "clean_now": ("Limpiar ahora", "Clean Now"),
    "name": ("Nombre", "Name"), "size": ("Tamaño", "Size"), "age": ("Antigüedad (días)", "Age (days)"), "items": ("{n} elementos · {size}", "{n} items · {size}"),
    "pick_temp": ("Elegí primero una carpeta temporal válida.", "First choose a valid temporary folder."),
    "confirm_clean": ("Se limpiarán {n} elementos ({size}) de:\n{path}\nModo: {mode}\n¿Continuar?", "Clean {n} items ({size}) from:\n{path}\nMode: {mode}\nContinue?"),
    "saved": ("Configuración guardada.", "Settings saved."), "invalid_number": ("Ingresá un número válido dentro del rango indicado.", "Enter a valid number within the indicated range."),
    "language_appearance": ("Idioma y apariencia", "Language & Appearance"), "language": ("Idioma", "Language"),
    "startup_behavior": ("Comportamiento al iniciar", "Startup Behavior"), "shift_seconds": ("Segundos para cancelar con Shift (0–15)", "Shift cancellation seconds (0–15)"),
    "notifications": ("Notificaciones", "Notifications"), "low_priority": ("Baja prioridad", "Low priority"), "delay": ("Demora al iniciar en segundos (0–60)", "Startup delay in seconds (0–60)"),
    "save_settings": ("Guardar ajustes", "Save Settings"), "utilities": ("Utilidades", "Utilities"), "open_log": ("Abrir registro", "Open Log"),
    "open_config": ("Abrir carpeta de configuración", "Open Config Folder"), "no_log": ("Todavía no se creó el registro.", "The log has not been created yet."), "about": ("Acerca de", "About"),
}
_UI_TEXT.update({'header_eyebrow': ('NANILABS FREESOFT · CLASIFICADOR DETERMINISTA DE ARCHIVOS', 'NANILABS FREESOFT ? DETERMINISTIC FILE ORGANIZER'), 'header_subtitle': ('Inspeccioná la distribución por categoría antes de mover un solo archivo o automatizá el orden en el inicio de Windows.', 'Inspect the category distribution before moving files or automate organization at Windows startup.'), 'windows_automation': ('AUTOMATIZACIÓN WINDOWS', 'WINDOWS AUTOMATION'), 'clean_temp_header': ('Limpiar temporal', 'Clean temp'), 'objective': ('DIRECTORIO OBJETIVO', 'TARGET DIRECTORY'), 'downloads': ('Descargas', 'Downloads'), 'documents': ('Documentos', 'Documents'), 'pictures': ('Imágenes', 'Pictures'), 'music': ('Música', 'Music'), 'simulate': ('Simular (F5)', 'Preview (F5)'), 'organize_now': ('Organizar ahora', 'Organize now'), 'preview_heading': ('SIMULACIÓN DE MOVIMIENTOS', 'MOVE PREVIEW'), 'filter': ('Filtrar:', 'Filter:'), 'clear_filter': ('Limpiar filtro', 'Clear filter'), 'file_heading': ('ARCHIVO SUELTO DETECTADO', 'FILE'), 'extension_heading': ('EXTENSION', 'EXTENSION'), 'destination_heading': ('SUBCARPETA DE DESTINO', 'DESTINATION FOLDER'), 'distribution': ('DISTRIBUCIÓN POR CATEGORÍA', 'DISTRIBUTION BY CATEGORY'), 'context_rules': ('REGLAS CONTEXTUALES ACTIVAS', 'PROFILE RULES'), 'protection': ('Protección activa: ignora subcarpetas, enlaces (.lnk/.url), descargas en curso (.crdownload/.part) y archivos ocultos.', 'Protection: skips subfolders, shortcuts, partial downloads and hidden files.'), 'no_pending': ('Sin archivos pendientes', 'No pending files'), 'other_categories': ('Otras categorías', 'Other categories'), 'auto_heading': ('EJECUCIÓN AUTOMÁTICA AL INICIAR WINDOWS', 'AUTOMATIC RUN AT WINDOWS STARTUP'), 'auto_subtitle': ('Carpetas monitoreadas en segundo plano al iniciar sesión', 'Folders organized when you sign in'), 'auto_explain': ('OrganEyes registra un script silencioso (OrganEyes.vbs) en el Inicio de Windows y ordena las carpetas configuradas. La limpieza temporal depende de la configuración. Mantener Shift al iniciar permite cancelar la ejecución.', 'OrganEyes registers OrganEyes.vbs in Windows Startup to organize configured folders. Temp cleanup depends on your settings. Hold Shift at startup to cancel.'), 'add_folder': ('Agregar carpeta automática...', 'Add automatic folder...'), 'remove_selected': ('Quitar seleccionada', 'Remove selected'), 'test_batch': ('Probar lote ahora', 'Preview batch'), 'enable_startup': ('Guardar y activar en Inicio de Windows', 'Save and enable Windows startup'), 'disable_startup': ('Desactivar inicio automático', 'Disable automatic startup'), 'startup_inactive': ('INICIO AUTOMÁTICO INACTIVO', 'AUTOMATIC STARTUP INACTIVE'), 'no_folder_selected': ('Sin carpeta seleccionada', 'No folder selected'), 'invalid_path': ('Ruta no válida o inexistente', 'Invalid or missing path'), 'no_files': ('0 archivos sueltos pendientes', '0 pending files'), 'invalid_path_title': ('Ruta inválida', 'Invalid path'), 'manual_invalid': ('No se pudo organizar: la ruta ingresada no es válida.', 'Could not organize: the path is invalid.'), 'manual_error': ('Error inesperado en modo manual.', 'Unexpected error in manual mode.'), 'no_changes_title': ('Sin cambios', 'No changes'), 'no_loose_status': ('Sin archivos sueltos para mover en la carpeta seleccionada.', 'No loose files to move in the selected folder.'), 'folder_organized': ('Carpeta organizada', 'Folder organized'), 'no_folders': ('Sin carpetas', 'No folders'), 'add_one_activate': ('Agregá al menos una carpeta para activar el modo automático.', 'Add at least one folder to enable automatic mode.'), 'auto_saved': ('Modo automático guardado y registrado en el Inicio de Windows.', 'Automatic mode saved and registered in Windows Startup.'), 'auto_enabled': ('Inicio automático activado', 'Automatic startup enabled'), 'auto_enabled_details': ('La configuración se guardó correctamente.\nOrganEyes ordenará las carpetas elegidas al iniciar sesión en Windows y se cerrará automáticamente.', 'Settings saved. OrganEyes will organize the selected folders at Windows sign-in and close automatically.'), 'auto_disabled_status': ('Inicio automático desactivado.', 'Automatic startup disabled.'), 'disabled': ('Desactivado', 'Disabled'), 'auto_removed': ('Se eliminó la tarea de inicio automático de Windows.', 'The Windows startup entry was removed.'), 'add_one_test': ('Agregá al menos una carpeta antes de probar.', 'Add at least one folder before previewing.'), 'simulation_done': ('Simulación completada', 'Preview complete'), 'batch_preview_done': ('Simulación del lote automático finalizada; no se movieron archivos.', 'Batch preview complete; no files were moved.'), 'new': ('Nuevo', 'New'), 'duplicate': ('Duplicar', 'Duplicate'), 'import_json': ('Importar JSON', 'Import JSON'), 'export_json': ('Exportar JSON', 'Export JSON'), 'reset_preset': ('Restablecer preset', 'Reset Preset'), 'delete_profile': ('Eliminar perfil', 'Delete Profile'), 'fallback': ('Destino alternativo', 'Fallback destination'), 'fallback_default': ('Otros', 'Other'), 'save_profile': ('Guardar perfil', 'Save Profile'), 'destination': ('Destino', 'Destination'), 'extensions': ('Extensiones', 'Extensions'), 'keywords_prefixes': ('Palabras / prefijos', 'Keywords / Prefixes'), 'folder_types': ('Tipos de carpeta', 'Folder Types'), 'add_rule': ('Agregar regla', 'Add Rule'), 'edit_rule': ('Editar regla', 'Edit Rule'), 'delete_rule': ('Eliminar regla', 'Delete Rule'), 'up': ('Subir', 'Up'), 'down': ('Bajar', 'Down'), 'live_test': ('Probador en vivo', 'Live Rule Tester'), 'keywords': ('Palabras clave (comas)', 'Keywords (comma-separated)'), 'prefixes': ('Prefijos (comas)', 'Prefixes (comma-separated)'), 'profile_name': ('Nombre del perfil:', 'Profile name:'), 'profile_exists': ('Ya existe un perfil con ese nombre.', 'A profile with that name already exists.'), 'invalid_destination': ('Ingresá un nombre y destino de carpeta válidos.', 'Enter a valid name and destination folder.'), 'confirm_delete_profile': ('¿Eliminar el perfil {name}?', 'Delete profile {name}?'), 'context_general': ('PERFIL ACTIVO', 'ACTIVE PROFILE'), 'context_general_desc': ('Las reglas del perfil seleccionado se evalúan en orden; la primera coincidencia determina el destino.', 'Rules in the selected profile are evaluated in order; the first match determines the destination.'), 'context_types': ('TIPOS DE CARPETA', 'FOLDER TYPES'), 'context_types_desc': ('Cada regla puede limitarse a imágenes, música, videos, documentos u otras carpetas.', 'Each rule can target pictures, music, videos, documents or other folders.'), 'startup_active': ('ACTIVO EN WINDOWS ({n} carpeta/s)', 'ACTIVE IN WINDOWS ({n} folders)'), 'filtered_summary': ('Mostrando {visible}/{total} archivo(s) · {categories} categoría(s)', 'Showing {visible}/{total} files ? {categories} categories'), 'preview_summary': ('{total} archivo(s) suelto(s) · {categories} categoría(s)', '{total} loose files ? {categories} categories'), 'folder_added': ('Carpeta agregada al lote automático: {folder}', 'Folder added to automatic batch: {folder}'), 'folder_removed': ('Carpeta quitada del lote automático: {folder}', 'Folder removed from automatic batch: {folder}'), 'unexpected_error': ('Ocurrió un error inesperado:\n{error}', 'An unexpected error occurred:\n{error}'), 'no_loose': ('No había archivos sueltos para ordenar en:\n{folder}', 'No loose files to organize in:\n{folder}'), 'organized_detail': ('Se clasificaron {total} archivo(s) en:\n{folder}\n\n{detail}', 'Organized {total} files in:\n{folder}\n\n{detail}'), 'organized_status': ('Organización completada. Archivos clasificados: {total}.', 'Organization complete. Files organized: {total}.'), 'batch_row': ('{folder} [{profile}]: {total} archivo(s)', '{folder} [{profile}]: {total} files')})
_UI_TEXT['extension_heading'] = ('EXTENSIÓN', 'EXTENSION')
for _key, (_es, _en) in _UI_TEXT.items():
    TEXTOS["es"][_key] = _es
    TEXTOS["en"][_key] = _en

def texto(clave: str, **fmt) -> str:
    """Devuelve el mensaje traducido segun ui.language (cae a ingles si falta la clave)."""
    try:
        idioma = cargar_configuracion()["ui"].get("language", "en")
    except Exception:
        idioma = "en"
    base = TEXTOS.get(idioma, TEXTOS["en"]).get(clave) or TEXTOS["en"].get(clave, clave)
    try:
        return base.format(**fmt)
    except (KeyError, IndexError):
        return base


def previsualizar_carpeta(ruta_carpeta: str | Path, perfil: str | None = None) -> list[tuple[str, str, str]]:
    """Simula la clasificación de los archivos sueltos en la carpeta sin moverlos."""
    carpeta = Path(ruta_carpeta).expanduser().resolve()
    if not carpeta.exists() or not carpeta.is_dir():
        return []
    filas: list[tuple[str, str, str]] = []
    try:
        for archivo in sorted(carpeta.iterdir(), key=lambda p: p.name.lower()):
            if debe_ignorar_archivo(archivo):
                continue
            ext = archivo.suffix.lower() or "(sin ext.)"
            destino = categoria_archivo(carpeta, archivo, perfil=perfil)
            filas.append((archivo.name, ext, destino))
    except OSError:
        return []
    return filas


def organizar_carpeta(ruta_carpeta: str | Path, perfil: str | None = None) -> dict[str, int]:
    """Organiza únicamente archivos sueltos según su propósito."""
    carpeta = Path(ruta_carpeta).expanduser().resolve()
    if not carpeta.exists():
        raise FileNotFoundError(f"La carpeta no existe: {carpeta}")
    if not carpeta.is_dir():
        raise NotADirectoryError(f"La ruta no es una carpeta: {carpeta}")
    resumen: Counter[str] = Counter()
    diario = {"timestamp": time.time(), "folder": str(carpeta), "moves": [], "created_dirs": []}
    _guardar_diario(diario)
    for archivo in carpeta.iterdir():
        if debe_ignorar_archivo(archivo):
            continue
        nombre_carpeta = categoria_archivo(carpeta, archivo, perfil=perfil)
        carpeta_destino = carpeta / nombre_carpeta
        try:
            nueva = not carpeta_destino.exists()
            carpeta_destino.mkdir(exist_ok=True)
            if nueva:
                diario["created_dirs"].append(str(carpeta_destino))
            destino = nombre_destino_disponible(carpeta_destino, archivo.name)
            diario["moves"].append({"from": str(archivo), "to": str(destino)})
            _guardar_diario(diario)
            os.rename(archivo, destino)
        except OSError:
            if diario["moves"] and diario["moves"][-1]["from"] == str(archivo):
                diario["moves"].pop()
                _guardar_diario(diario)
            continue
        resumen[nombre_carpeta] += 1
    return dict(resumen)


def _guardar_diario(data: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    nombre = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CONFIG_DIR, delete=False) as archivo:
            nombre = archivo.name
            json.dump(data, archivo, ensure_ascii=False, indent=2)
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(nombre, CONFIG_DIR / "last_run.json")
    finally:
        if nombre and os.path.exists(nombre):
            os.unlink(nombre)


def deshacer_ultima_organizacion() -> dict[str, int]:
    resumen = {"restored": 0, "skipped": 0}
    try:
        diario = json.loads((CONFIG_DIR / "last_run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return resumen
    carpeta = Path(diario["folder"])
    for move in reversed(diario["moves"]):
        origen, destino = Path(move["to"]), Path(move["from"])
        try:
            if destino.parent != carpeta or origen.parent.parent != carpeta or not origen.is_file() or origen.is_symlink() or destino.exists():
                resumen["skipped"] += 1
                continue
            os.rename(origen, destino)
            resumen["restored"] += 1
        except OSError:
            resumen["skipped"] += 1
    for nombre in diario.get("created_dirs", []):
        ruta = Path(nombre)
        try:
            if ruta.parent == carpeta and not ruta.is_symlink():
                ruta.rmdir()
        except OSError:
            pass
    return resumen


def _tamano_item(item: Path) -> int:
    """Tamaño en bytes de un archivo o carpeta (0 si no se puede leer)."""
    try:
        if item.is_symlink():
            return 0
        if item.is_file():
            return item.stat().st_size
        return sum(f.stat().st_size for f in item.rglob("*") if f.is_file() and not f.is_symlink())
    except OSError:
        return 0


def formatear_tamano(bytes_: int) -> str:
    valor = float(bytes_)
    for unidad in ("B", "KB", "MB", "GB"):
        if valor < 1024 or unidad == "GB":
            return f"{valor:.0f} {unidad}" if unidad == "B" else f"{valor:.1f} {unidad}"
        valor /= 1024
    return f"{bytes_} B"


def registrar_log(mensaje: str) -> None:
    """Guarda un historial corto (últimas ~200 líneas) en %APPDATA%/OrganEyes/organeyes.log."""
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        ruta = CONFIG_DIR / "organeyes.log"
        lineas = ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []
        lineas.append(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {mensaje}")
        ruta.write_text("\n".join(lineas[-200:]) + "\n", encoding="utf-8")
    except OSError:
        pass


def _es_enlace(ruta: Path) -> bool:
    try:
        info = ruta.lstat()
        return ruta.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
    except OSError:
        return True


def validar_ruta_temporal(path: str | Path) -> bool:
    if not str(path).strip():
        return False
    ruta = Path(path).expanduser()
    if not ruta.is_absolute() or not ruta.is_dir():
        return False
    try:
        if any(_es_enlace(p) for p in (ruta, *ruta.parents)):
            return False
        ruta = ruta.resolve()
        protegidas = [Path.home(), *(Path.home() / n for n in ("Desktop", "Documents", "Downloads", "Escritorio", "Documentos", "Descargas"))]
        protegidas += [Path(os.environ[n]) for n in ("WINDIR", "SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData") if os.environ.get(n)]
        if ruta == Path(ruta.anchor):
            return False
        for protegida in protegidas:
            protegida = protegida.resolve()
            if ruta == protegida or (protegida != Path.home().resolve() and protegida in ruta.parents and protegida.name.lower() not in {"desktop", "documents", "downloads", "escritorio", "documentos", "descargas"}):
                return False
        return True
    except OSError:
        return False


def _parametros_temp(config: dict | None) -> dict:
    data = config if config is not None else cargar_configuracion()
    return data.get("temp_cleanup", data)


def previsualizar_limpieza_temporal(config: dict | None = None) -> list[tuple[str, int, float]]:
    params = _parametros_temp(config)
    ruta = params.get("path", "")
    if not validar_ruta_temporal(ruta):
        return []
    conservar = {str(n).casefold() for n in params.get("keep_names", ["desktop.ini"])}
    dias = max(0, float(params.get("older_than_days", 0)))
    resultado = []
    for item in Path(ruta).iterdir():
        try:
            if item.name.casefold() in conservar or _es_enlace(item):
                continue
            if item.is_dir() and any(_es_enlace(Path(root) / name) for root, dirs, files in os.walk(item, followlinks=False) for name in dirs + files):
                continue
            edad = max(0, (time.time() - item.stat().st_mtime) / 86400)
            if edad >= dias:
                resultado.append((item.name, _tamano_item(item), edad))
        except OSError:
            continue
    return resultado


def _enviar_papelera(item: Path) -> bool:
    class SHFILEOPSTRUCT(ctypes.Structure):
        _fields_ = [("hwnd", ctypes.c_void_p), ("wFunc", ctypes.c_uint), ("pFrom", ctypes.c_wchar_p), ("pTo", ctypes.c_wchar_p), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", ctypes.c_bool), ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_wchar_p)]
    try:
        op = SHFILEOPSTRUCT(None, 3, str(item) + "\0\0", None, 0x40 | 0x10 | 0x400, False, None, None)
        return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted
    except (OSError, AttributeError):
        return False


def vaciar_carpeta_temporal(config_or_params: dict | None = None) -> tuple[int, int]:
    params = _parametros_temp(config_or_params)
    mode = params.get("mode", "delete")
    if mode not in ("delete", "recycle_bin"):
        return 0, 0
    eliminados = liberados = 0
    for nombre, tamano, _ in previsualizar_limpieza_temporal(params):
        item = Path(params["path"]) / nombre
        try:
            if _es_enlace(item):
                continue
            if mode == "recycle_bin":
                if not _enviar_papelera(item):
                    continue
            elif item.is_dir():
                def _forzar(func, ruta, _exc):
                    try:
                        os.chmod(ruta, stat.S_IWRITE)
                        func(ruta)
                    except OSError:
                        pass

                shutil.rmtree(item, onerror=_forzar)
            else:
                try:
                    item.unlink()
                except PermissionError:
                    os.chmod(item, stat.S_IWRITE)
                    item.unlink()
            if not item.exists():
                eliminados += 1
                liberados += tamano
        except OSError:
            continue
    return eliminados, liberados


def sugerir_carpeta_usuario() -> Path:
    """
    Devuelve una carpeta comun del usuario para abrir el selector.
    Prioriza Descargas/Downloads si existen; si no, usa la carpeta personal.
    """
    candidatas = [Path.home() / nombre for nombre in CARPETAS_SUGERIDAS_USUARIO]

    for ruta in candidatas:
        if ruta.exists() and ruta.is_dir():
            return ruta

    return Path.home()


def configuracion_predeterminada() -> dict:
    idioma = (locale.getlocale()[0] or "en").lower()
    return {"config_version": 2, "folders": [],
            "temp_cleanup": {"enabled": False, "path": "", "mode": "delete", "older_than_days": 0, "keep_names": ["desktop.ini"]},
            "startup": {"enabled": False, "shift_cancel_seconds": 5, "notifications": True, "low_priority": True, "run_delay_seconds": 0},
            "ui": {"language": "es" if idioma.startswith("es") else "en", "theme": "oscuro"},
            "profiles": {}}


def cargar_configuracion(ruta: str | Path | None = None) -> dict:
    """Carga y migra configuraciones antiguas sin descartar claves desconocidas."""
    try:
        raw = json.loads(Path(ruta or CONFIG_PATH).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raw = {}
    except (OSError, ValueError):
        raw = {}
    defaults = configuracion_predeterminada()
    if "ui" not in raw and "carpetas_automaticas" in raw:
        raw["ui"] = {"language": "es"}
    if "folders" not in raw and isinstance(raw.get("carpetas_automaticas"), list):
        raw["folders"] = [{"path": str(p), "profile": "Personal (NaniPC)"} for p in raw["carpetas_automaticas"]]
    if "tema" in raw and not isinstance(raw.get("ui"), dict):
        raw["ui"] = {"theme": raw["tema"]}
    elif "tema" in raw and "theme" not in raw["ui"]:
        raw["ui"]["theme"] = raw["tema"]
    for key, value in raw.items():
        if isinstance(defaults.get(key), dict) and isinstance(value, dict):
            defaults[key].update(value)
        else:
            defaults[key] = value
    defaults["config_version"] = 2
    return defaults


def guardar_configuracion(config: list[str] | dict, ruta: str | Path | None = None) -> None:
    destino = Path(ruta or CONFIG_PATH)
    data = cargar_configuracion(destino)
    if isinstance(config, list):
        data["carpetas_automaticas"] = config
        data["folders"] = [{"path": p, "profile": "Personal (NaniPC)"} for p in config]
    else:
        data.update(config)
    destino.parent.mkdir(parents=True, exist_ok=True)
    nombre = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destino.parent, delete=False) as archivo:
            nombre = archivo.name
            json.dump(data, archivo, indent=2, ensure_ascii=False)
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(nombre, destino)
    finally:
        if nombre and os.path.exists(nombre):
            os.unlink(nombre)


def obtener_carpetas_automaticas() -> list[Path]:
    data = cargar_configuracion()
    return [Path(item["path"]).expanduser().resolve() for item in data["folders"] if isinstance(item, dict) and item.get("path")]


def crear_inicio_automatico() -> None:
    """Crea una única entrada de inicio silenciosa en formato VBS."""
    STARTUP_DIR.mkdir(parents=True, exist_ok=True)
    if getattr(sys, "frozen", False):
        comando = f'"{Path(sys.executable).resolve()}" --run-auto'
    else:
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        comando = f'"{pythonw}" "{Path(__file__).resolve()}" --run-auto'
    contenido = (
        'Set WshShell = CreateObject("WScript.Shell")\n'
        f'WshShell.Run "{comando.replace(chr(34), chr(34) * 2)}", 0, False\n'
    )
    STARTUP_BAT.unlink(missing_ok=True)
    STARTUP_VBS.write_text(contenido, encoding="utf-8")


def eliminar_inicio_automatico() -> None:
    """Elimina las entradas de inicio actual y anterior."""
    STARTUP_BAT.unlink(missing_ok=True)
    STARTUP_VBS.unlink(missing_ok=True)


def ejecutar_modo_automatico() -> list[str]:
    """
    Corre el organizador sobre las carpetas guardadas.
    Esta funcion esta pensada para el inicio automatico de Windows.
    """
    resultados: list[str] = []

    for carpeta in obtener_carpetas_automaticas():
        if not carpeta.exists():
            resultados.append(f"No existe: {carpeta}")
            continue

        resumen = organizar_carpeta(carpeta)
        if resumen:
            total = sum(resumen.values())
            resultados.append(f"Ordenado: {carpeta} ({total} archivos)")
        else:
            resultados.append(f"Sin cambios: {carpeta}")

    return resultados


def mostrar_notificacion(titulo: str, mensaje: str) -> None:
    """
    Muestra una notificacion simple en Windows.
    Si falla, no interrumpe la ejecucion.
    """
    if not MOSTRAR_NOTIFICACIONES_AUTOMATICAS:
        return

    script = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = [System.Drawing.SystemIcons]::Information
$notify.BalloonTipIcon = [System.Windows.Forms.ToolTipIcon]::Info
$notify.BalloonTipTitle = '{titulo.replace("'", "''")}'
$notify.BalloonTipText = '{mensaje.replace("'", "''")}'
$notify.Visible = $true
$notify.ShowBalloonTip(5000)
Start-Sleep -Seconds 6
$notify.Dispose()
"""

    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
            check=False,
            creationflags=0x08000000,
        )
    except Exception:
        pass


def bajar_prioridad_proceso() -> None:
    """Pone el proceso en prioridad idle para no competir con el arranque de Windows."""
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x00000040)
    except Exception:
        pass


def shift_presionado() -> bool:
    """
    Detecta si Shift esta presionado.
    Sirve como salida de emergencia para saltar el modo automatico.
    """
    vk_shift = 0x10
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk_shift) & 0x8000)


def automatico_cancelado_por_usuario(segundos: float | None = None) -> bool:
    """
    Da unos segundos para cancelar el arranque automatico manteniendo Shift.
    Esto ayuda si una configuracion molesta al iniciar Windows.
    """
    fin = time.time() + (VENTANA_CANCELACION_SEGUNDOS if segundos is None else segundos)

    while time.time() < fin:
        if shift_presionado():
            return True
        time.sleep(0.1)

    return False


REGLAS_CONTEXTO = (
    (
        "Descargas / General",
        "Instaladores (.exe/.msi/.ps1), Juegos y Mods, Archivos Comprimidos, Documentos, Imágenes, Videos, Audio y Otros.",
    ),
    (
        "Imágenes / Pictures",
        "Prioriza capturas ('Screenshots'), fotografías de cámara ('Fotos y Cámara') y recursos gráficos ('Diseño e IA').",
    ),
    (
        "Documentos / Documents",
        "Detecta apuntes/trabajos UADER ('Académico'), textos y planillas ('Documentos Personales') y 'Archivos Comprimidos'.",
    ),
    (
        "Música / Music",
        "Separa notas de voz y locuciones ('Locuciones y Grabaciones') de másters y proyectos ('Pistas y Proyectos').",
    ),
    (
        "Videos / Vídeos",
        "Distingue clips de juego/capturadora ('Captures') de metrajes y proyectos ('Proyectos y Ediciones').",
    ),
)


class OrganEyesApp:
    """Interfaz de escritorio de OrganEyes — Estación de Clasificación de Archivos."""

    PALETAS = {
        "claro": {
            "BG": "#f4f6f8",
            "SURFACE": "#ffffff",
            "SURFACE_ALT": "#e9eef5",
            "BORDER": "#d8dee6",
            "TEXT": "#111827",
            "MUTED": "#334155",
            "SUBTLE": "#64748b",
            "ACCENT": "#1d4ed8",
            "ACCENT_HOVER": "#1e40af",
            "AMBER": "#b45309",
            "BAR_COLORS": ("#1d4ed8", "#0d9488", "#c2410c", "#7c3aed", "#059669", "#db2777"),
        },
        "oscuro": {
            "BG": "#0e1217",
            "SURFACE": "#151b23",
            "SURFACE_ALT": "#1b2434",
            "BORDER": "#26303d",
            "TEXT": "#f1f5f9",
            "MUTED": "#94a3b8",
            "SUBTLE": "#64748b",
            "ACCENT": "#22d3ee",
            "ACCENT_HOVER": "#0891b2",
            "AMBER": "#f59e0b",
            "BAR_COLORS": ("#22d3ee", "#14b8a6", "#f97316", "#a855f7", "#10b981", "#ec4899"),
        },
    }

    BG = PALETAS["claro"]["BG"]
    SURFACE = PALETAS["claro"]["SURFACE"]
    SURFACE_ALT = PALETAS["claro"]["SURFACE_ALT"]
    BORDER = PALETAS["claro"]["BORDER"]
    TEXT = PALETAS["claro"]["TEXT"]
    MUTED = PALETAS["claro"]["MUTED"]
    SUBTLE = PALETAS["claro"]["SUBTLE"]
    ACCENT = PALETAS["claro"]["ACCENT"]
    ACCENT_HOVER = PALETAS["claro"]["ACCENT_HOVER"]
    AMBER = PALETAS["claro"]["AMBER"]

    def __init__(self) -> None:
        try:
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
        except Exception:
            pass

        self.tema_actual = cargar_configuracion()["ui"]["theme"]
        if self.tema_actual not in self.PALETAS:
            self.tema_actual = "oscuro"
        self._aplicar_variables_paleta(self.tema_actual)

        self.root = tk.Tk()
        self.root.title(f"{NOMBRE_APP} — Estudio de Clasificación de Archivos ({MARCA_APP})")
        self.root.geometry("1160x760")
        self.root.minsize(980, 680)
        self.root.configure(bg=self.BG)
        self.root.after(50, self._ajustar_ventana_inicial)

        self.modo = tk.StringVar(value="manual")
        self.carpeta_manual = tk.StringVar(value=str(sugerir_carpeta_usuario()))
        self.perfil_manual = tk.StringVar(value=perfil_de_carpeta(Path(self.carpeta_manual.get())))
        self.filtro_preview = tk.StringVar(value="")
        self.estado = tk.StringVar(value="Listo para inspeccionar y organizar archivos sueltos.")
        self.resumen_preview = tk.StringVar(value="Analizando carpeta seleccionada...")
        self.estado_inicio = tk.StringVar(value="")
        self._filas_cache: list[tuple[str, str, str]] = []
        self._conteo_categorias: dict[str, int] = {}
        self._distribucion_visual: dict[str, float] = {}
        self._animacion_id = None

        self.estilo = ttk.Style()
        self.estilo.theme_use("clam")
        self._configurar_estilos()

        self.frame_manual: ttk.Frame | None = None
        self.frame_automatico: ttk.Frame | None = None
        self.lista_carpetas: tk.Listbox | None = None
        self.tabla_preview: ttk.Treeview | None = None
        self.canvas_distribucion: tk.Canvas | None = None
        self.btn_tab_manual: tk.Button | None = None
        self.btn_tab_auto: tk.Button | None = None
        self.btn_tema: ttk.Button | None = None
        self.contenedor_raiz: ttk.Frame | None = None

        self._construir_ui()
        self._actualizar_estado_inicio()
        self._actualizar_modo()
        self._refrescar_preview()

        self.root.bind("<F5>", lambda _e: self._refrescar_preview())
        self.root.bind("<Control-o>", lambda _e: self._seleccionar_carpeta_manual())
        self.root.bind("<Control-Return>", lambda _e: self._ejecutar_manual())

    def _aplicar_variables_paleta(self, nombre_tema: str) -> None:
        pal = self.PALETAS[nombre_tema]
        self.BG = pal["BG"]
        self.SURFACE = pal["SURFACE"]
        self.SURFACE_ALT = pal["SURFACE_ALT"]
        self.BORDER = pal["BORDER"]
        self.TEXT = pal["TEXT"]
        self.MUTED = pal["MUTED"]
        self.SUBTLE = pal["SUBTLE"]
        self.ACCENT = pal["ACCENT"]
        self.ACCENT_HOVER = pal["ACCENT_HOVER"]
        self.AMBER = pal["AMBER"]
        self.BAR_COLORS = pal["BAR_COLORS"]

    def _alternar_tema(self) -> None:
        anterior = self.PALETAS[self.tema_actual]
        nuevo = "oscuro" if self.tema_actual == "claro" else "claro"
        data = cargar_configuracion()
        data["tema"] = nuevo
        data["ui"]["theme"] = nuevo
        try:
            guardar_configuracion(data)
        except OSError as error:
            messagebox.showerror("Tema", f"No se pudo guardar la preferencia: {error}", parent=self.root)
            return
        self.tema_actual = nuevo
        self._aplicar_variables_paleta(nuevo)
        self.root.configure(bg=self.BG)
        self._configurar_estilos()
        # Los widgets Tk no heredan ttk.Style: sustituir sus colores semánticos.
        colores = {anterior[k]: self.PALETAS[nuevo][k] for k in
                   ("BG", "SURFACE", "SURFACE_ALT", "BORDER", "TEXT", "MUTED", "SUBTLE", "ACCENT", "AMBER")}
        def actualizar(widget):
            if isinstance(widget, (tk.Frame, tk.Label, tk.Button, tk.Canvas, tk.Listbox)):
                for opcion in ("background", "foreground", "highlightbackground", "selectbackground"):
                    try:
                        actual = widget.cget(opcion)
                        if actual in colores:
                            widget.configure(**{opcion: colores[actual]})
                    except tk.TclError:
                        pass
            for hijo in widget.winfo_children():
                actualizar(hijo)
        actualizar(self.contenedor_raiz)
        self.lista_carpetas.configure(selectforeground="#0e1217" if nuevo == "oscuro" else "#ffffff")
        self.btn_tema.configure(text=texto("theme_light" if nuevo == "claro" else "theme_dark"))
        self.btn_tema_ajustes.configure(text=texto("theme_light" if nuevo == "claro" else "theme_dark"))
        self._actualizar_modo()
        self._dibujar_grafico_distribucion()

    def _ajustar_ventana_inicial(self) -> None:
        try:
            self.root.state("zoomed")
            return
        except tk.TclError:
            pass

        ancho, alto = 1160, 760
        pantalla_ancho = self.root.winfo_screenwidth()
        pantalla_alto = self.root.winfo_screenheight()
        x = max((pantalla_ancho - ancho) // 2, 0)
        y = max((pantalla_alto - alto) // 2, 0)
        self.root.geometry(f"{ancho}x{alto}+{x}+{y}")

    def _configurar_estilos(self) -> None:
        self.estilo.configure("App.TFrame", background=self.BG)
        self.estilo.configure("Surface.TFrame", background=self.SURFACE)
        self.estilo.configure("SurfaceAlt.TFrame", background=self.SURFACE_ALT)
        self.estilo.configure(
            "Eyebrow.TLabel",
            background=self.BG,
            foreground=self.ACCENT,
            font=("Consolas", 9, "bold"),
        )
        self.estilo.configure(
            "Title.TLabel",
            background=self.BG,
            foreground=self.TEXT,
            font=("Segoe UI Semibold", 20),
        )
        self.estilo.configure(
            "Subtitle.TLabel",
            background=self.BG,
            foreground=self.MUTED,
            font=("Segoe UI", 10),
        )
        self.estilo.configure(
            "Section.TLabel",
            background=self.SURFACE,
            foreground=self.TEXT,
            font=("Segoe UI Semibold", 11),
        )
        self.estilo.configure(
            "MonoTag.TLabel",
            background=self.SURFACE,
            foreground=self.AMBER,
            font=("Consolas", 9, "bold"),
        )
        self.estilo.configure(
            "Body.TLabel",
            background=self.SURFACE,
            foreground=self.MUTED,
            font=("Segoe UI", 10),
        )
        self.estilo.configure(
            "Status.TLabel",
            background=self.SURFACE_ALT,
            foreground=self.TEXT,
            font=("Consolas", 9),
        )
        texto_acento = "#0e1217" if self.tema_actual == "oscuro" else "#ffffff"
        self.estilo.configure(
            "Accent.TButton",
            background=self.ACCENT,
            foreground=texto_acento,
            borderwidth=0,
            focusthickness=0,
            padding=(14, 8),
            font=("Segoe UI Semibold", 10),
        )
        self.estilo.map("Accent.TButton", background=[("active", self.ACCENT_HOVER)])
        self.estilo.configure(
            "Soft.TButton",
            background=self.SURFACE_ALT,
            foreground=self.TEXT,
            borderwidth=1,
            focusthickness=0,
            padding=(11, 7),
            font=("Segoe UI", 9),
        )
        self.estilo.map("Soft.TButton", background=[("active", self.BORDER)])
        self.estilo.configure(
            "Chip.TButton",
            background=self.SURFACE_ALT,
            foreground=self.MUTED,
            borderwidth=0,
            focusthickness=0,
            padding=(9, 4),
            font=("Segoe UI Semibold", 9),
        )
        self.estilo.map("Chip.TButton", background=[("active", self.BORDER)], foreground=[("active", self.TEXT)])
        self.estilo.configure(
            "Path.TEntry",
            fieldbackground=self.BG,
            foreground=self.TEXT,
            insertcolor=self.TEXT,
            borderwidth=1,
            padding=7,
        )
        self.estilo.configure(
            "Preview.Treeview",
            background=self.BG,
            fieldbackground=self.BG,
            foreground=self.TEXT,
            rowheight=28,
            borderwidth=0,
            font=("Segoe UI", 9),
        )
        self.estilo.configure(
            "Preview.Treeview.Heading",
            background=self.SURFACE_ALT,
            foreground=self.MUTED,
            relief="flat",
            padding=(8, 6),
            font=("Consolas", 9, "bold"),
        )
        self.estilo.map(
            "Preview.Treeview",
            background=[("selected", self.ACCENT)],
            foreground=[("selected", texto_acento)],
        )

    def _construir_ui(self) -> None:
        contenedor = ttk.Frame(self.root, style="App.TFrame", padding=(22, 16, 22, 12))
        contenedor.pack(fill="both", expand=True)
        self.contenedor_raiz = contenedor

        # Cabecera principal
        cabecera = ttk.Frame(contenedor, style="App.TFrame")
        cabecera.pack(fill="x", pady=(0, 12))

        col_izq = ttk.Frame(cabecera, style="App.TFrame")
        col_izq.pack(side="left", fill="x", expand=True)
        ttk.Label(
            col_izq,
            text=texto('header_eyebrow'),
            style="Eyebrow.TLabel",
        ).pack(anchor="w")
        ttk.Label(col_izq, text=NOMBRE_APP, style="Title.TLabel").pack(anchor="w", pady=(1, 2))
        ttk.Label(
            col_izq,
            text=texto('header_subtitle'),
            style="Subtitle.TLabel",
        ).pack(anchor="w")

        col_der = tk.Frame(cabecera, bg=self.SURFACE, highlightbackground=self.BORDER, highlightthickness=1, padx=12, pady=8)
        col_der.pack(side="right", anchor="ne")

        fila_top_der = tk.Frame(col_der, bg=self.SURFACE)
        fila_top_der.pack(fill="x")
        tk.Label(
            fila_top_der,
            text=texto('windows_automation'),
            bg=self.SURFACE,
            fg=self.SUBTLE,
            font=("Consolas", 8, "bold"),
        ).pack(side="left", padx=(0, 10))
        tk.Label(
            fila_top_der,
            textvariable=self.estado_inicio,
            bg=self.SURFACE,
            fg=self.AMBER,
            font=("Consolas", 9, "bold"),
        ).pack(side="right")

        fila_btns_der = tk.Frame(col_der, bg=self.SURFACE)
        fila_btns_der.pack(fill="x", pady=(6, 0))
        self.btn_tema = ttk.Button(
            fila_btns_der,
            text=texto("theme_light" if self.tema_actual == "claro" else "theme_dark"),
            command=self._alternar_tema,
            style="Soft.TButton",
        )
        self.btn_tema.pack(side="left", padx=(0, 6))
        ttk.Button(
            fila_btns_der,
            text=texto('clean_temp_header'),
            command=self._limpiar_temp_manual,
            style="Soft.TButton",
        ).pack(side="right")

        # Barra de navegación por modo
        barra_modos = tk.Frame(contenedor, bg=self.SURFACE, highlightbackground=self.BORDER, highlightthickness=1)
        barra_modos.pack(fill="x", pady=(0, 12))

        for modo, atributo, clave in (("manual", "btn_tab_manual", "manual_tab"),
                ("automatico", "btn_tab_auto", "auto_tab"), ("reglas", "btn_tab_reglas", "rules_tab"),
                ("temporal", "btn_tab_temporal", "temp_tab"), ("ajustes", "btn_tab_ajustes", "settings_tab")):
            boton = tk.Button(barra_modos, text=texto(clave), command=lambda m=modo: self._cambiar_modo(m),
                              bd=0, padx=18, pady=9, font=("Segoe UI Semibold", 10))
            boton.pack(side="left")
            setattr(self, atributo, boton)

        cuerpo = tk.Frame(contenedor, bg=self.SURFACE, highlightbackground=self.BORDER, highlightthickness=1)
        cuerpo.pack(fill="both", expand=True)

        self.frame_manual = ttk.Frame(cuerpo, style="Surface.TFrame", padding=16)
        self._construir_manual(self.frame_manual)

        self.frame_automatico = ttk.Frame(cuerpo, style="Surface.TFrame", padding=16)
        self._construir_automatico(self.frame_automatico)
        self.frame_reglas = ttk.Frame(cuerpo, style="Surface.TFrame", padding=16)
        self.frame_temporal = ttk.Frame(cuerpo, style="Surface.TFrame", padding=16)
        self.frame_ajustes = ttk.Frame(cuerpo, style="Surface.TFrame", padding=16)
        self._construir_reglas(self.frame_reglas)
        self._construir_temporal(self.frame_temporal)
        self._construir_ajustes(self.frame_ajustes)

        # Barra de estado inferior
        pie = tk.Frame(
            contenedor,
            bg=self.SURFACE_ALT,
            highlightbackground=self.BORDER,
            highlightthickness=1,
            padx=12,
            pady=7,
        )
        pie.pack(fill="x", pady=(10, 0))
        ttk.Label(pie, textvariable=self.estado, style="Status.TLabel").pack(side="left")
        tk.Label(
            pie,
            text=MARCA_APP,
            bg=self.SURFACE_ALT,
            fg=self.SUBTLE,
            font=("Consolas", 9),
        ).pack(side="right")

    def _elegir_carpeta_rapida(self, candidatos: tuple[str, ...]) -> None:
        home = Path.home()
        for nombre in candidatos:
            ruta = home / nombre
            if ruta.exists() and ruta.is_dir():
                self.carpeta_manual.set(str(ruta))
                self.perfil_manual.set(perfil_de_carpeta(ruta))
                self._refrescar_preview()
                self.estado.set(f"Directorio rápido cargado: {ruta}")
                return
        self.estado.set(f"No se encontró acceso rápido para {candidatos[0]} en {home}")

    def _construir_manual(self, parent: ttk.Frame) -> None:
        # Barra de selección de ruta y acciones
        barra_ruta = ttk.Frame(parent, style="Surface.TFrame")
        barra_ruta.pack(fill="x", pady=(0, 12))

        fila_chips = ttk.Frame(barra_ruta, style="Surface.TFrame")
        fila_chips.pack(fill="x", pady=(0, 6))
        ttk.Label(
            fila_chips,
            text=texto('objective'),
            style="MonoTag.TLabel",
        ).pack(side="left", padx=(0, 12))

        accesos = (
            (texto('downloads'), ("Downloads", "Descargas")),
            (texto('documents'), ("Documents", "Documentos")),
            (texto('pictures'), ("Pictures", "Imágenes", "Imagenes")),
            ("Videos", ("Videos", "Vídeos")),
            (texto('music'), ("Music", "Música", "Musica")),
        )
        for etiqueta, nombres in accesos:
            ttk.Button(
                fila_chips,
                text=etiqueta,
                command=lambda n=nombres: self._elegir_carpeta_rapida(n),
                style="Chip.TButton",
            ).pack(side="left", padx=(0, 4))

        fila = ttk.Frame(barra_ruta, style="Surface.TFrame")
        fila.pack(fill="x")

        entrada = ttk.Entry(fila, textvariable=self.carpeta_manual, style="Path.TEntry", font=("Consolas", 10))
        entrada.pack(side="left", fill="x", expand=True, padx=(0, 8))
        entrada.bind("<Return>", lambda _e: self._refrescar_preview())

        ttk.Button(
            fila,
            text=texto("browse"),
            command=self._seleccionar_carpeta_manual,
            style="Soft.TButton",
        ).pack(side="left", padx=(0, 6))

        ttk.Button(
            fila,
            text=texto('simulate'),
            command=self._refrescar_preview,
            style="Soft.TButton",
        ).pack(side="left", padx=(0, 6))

        ttk.Button(
            fila,
            text=texto('organize_now'),
            command=self._ejecutar_manual,
            style="Accent.TButton",
        ).pack(side="left")

        fila_perfil = ttk.Frame(barra_ruta, style="Surface.TFrame")
        fila_perfil.pack(fill="x", pady=(8, 0))
        ttk.Label(fila_perfil, text=texto("profile"), style="Body.TLabel").pack(side="left", padx=(0, 8))
        selector = ttk.Combobox(fila_perfil, textvariable=self.perfil_manual,
                               values=nombres_de_perfiles(), state="readonly", width=24)
        self.selector_perfil_manual = selector
        selector.pack(side="left")
        selector.bind("<<ComboboxSelected>>", lambda _e: self._refrescar_preview())
        ttk.Button(fila_perfil, text=texto("undo"), command=self._deshacer_manual,
                   style="Soft.TButton").pack(side="right")

        # Panel dividido: Vista previa a la izquierda + Gráfico y Reglas a la derecha
        panel_dividido = ttk.Frame(parent, style="Surface.TFrame")
        panel_dividido.pack(fill="both", expand=True)
        panel_dividido.columnconfigure(0, weight=3)
        panel_dividido.columnconfigure(1, weight=2)
        panel_dividido.rowconfigure(0, weight=1)

        # Columna izquierda: Filtro en vivo + Tabla de simulación
        col_tabla = tk.Frame(
            panel_dividido,
            bg=self.SURFACE,
            highlightbackground=self.BORDER,
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        col_tabla.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        enc_tabla = ttk.Frame(col_tabla, style="Surface.TFrame")
        enc_tabla.pack(fill="x", pady=(0, 6))
        ttk.Label(
            enc_tabla,
            text=texto('preview_heading'),
            style="Section.TLabel",
        ).pack(side="left")
        ttk.Label(
            enc_tabla,
            textvariable=self.resumen_preview,
            style="MonoTag.TLabel",
        ).pack(side="right")

        barra_filtro = ttk.Frame(col_tabla, style="Surface.TFrame")
        barra_filtro.pack(fill="x", pady=(0, 8))
        ttk.Label(
            barra_filtro,
            text=texto('filter'),
            style="Body.TLabel",
        ).pack(side="left", padx=(0, 6))
        ent_filtro = ttk.Entry(
            barra_filtro,
            textvariable=self.filtro_preview,
            style="Path.TEntry",
            font=("Segoe UI", 9),
        )
        ent_filtro.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ent_filtro.bind("<KeyRelease>", lambda _e: self._aplicar_filtro_tabla())
        ttk.Button(
            barra_filtro,
            text=texto('clear_filter'),
            command=self._limpiar_filtro_preview,
            style="Chip.TButton",
        ).pack(side="right")

        marco_tree = ttk.Frame(col_tabla, style="Surface.TFrame")
        marco_tree.pack(fill="both", expand=True)

        columnas = ("archivo", "extension", "destino")
        self.tabla_preview = ttk.Treeview(
            marco_tree,
            columns=columnas,
            show="headings",
            style="Preview.Treeview",
        )
        self.tabla_preview.heading("archivo", text=texto('file_heading'), anchor="w")
        self.tabla_preview.heading("extension", text=texto('extension_heading'), anchor="w")
        self.tabla_preview.heading("destino", text=texto('destination_heading'), anchor="w")
        self.tabla_preview.column("archivo", width=280, anchor="w")
        self.tabla_preview.column("extension", width=90, anchor="w")
        self.tabla_preview.column("destino", width=195, anchor="w")

        scroll = ttk.Scrollbar(marco_tree, orient="vertical", command=self.tabla_preview.yview)
        self.tabla_preview.configure(yscrollcommand=scroll.set)
        self.tabla_preview.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        # Columna derecha: Gráfico de distribución por categoría + Reglas de clasificación
        col_reglas = tk.Frame(
            panel_dividido,
            bg=self.SURFACE,
            highlightbackground=self.BORDER,
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        col_reglas.grid(row=0, column=1, sticky="nsew")

        ttk.Label(
            col_reglas,
            text=texto('distribution'),
            style="Section.TLabel",
        ).pack(anchor="w", pady=(0, 6))

        self.canvas_distribucion = tk.Canvas(
            col_reglas,
            bg=self.BG,
            height=145,
            highlightthickness=1,
            highlightbackground=self.BORDER,
        )
        self.canvas_distribucion.pack(fill="x", pady=(0, 10))
        self.canvas_distribucion.bind("<Configure>", lambda _e: self._dibujar_grafico_distribucion())

        ttk.Label(
            col_reglas,
            text=texto('context_rules'),
            style="Section.TLabel",
        ).pack(anchor="w", pady=(0, 6))

        for ctx, desc in ((texto("context_general"), texto("context_general_desc")), (texto("context_types"), texto("context_types_desc"))):
            item = tk.Frame(col_reglas, bg=self.SURFACE_ALT, padx=9, pady=5)
            item.pack(fill="x", pady=(0, 5))
            tk.Label(
                item,
                text=ctx,
                bg=self.SURFACE_ALT,
                fg=self.ACCENT,
                font=("Consolas", 9, "bold"),
                anchor="w",
            ).pack(fill="x")
            tk.Label(
                item,
                text=desc,
                bg=self.SURFACE_ALT,
                fg=self.MUTED,
                font=("Segoe UI", 8),
                justify="left",
                wraplength=320,
                anchor="w",
            ).pack(fill="x", pady=(1, 0))

        nota = tk.Frame(col_reglas, bg=self.SURFACE, pady=2)
        nota.pack(fill="x", side="bottom")
        tk.Label(
            nota,
            text=texto('protection'),
            bg=self.SURFACE,
            fg=self.SUBTLE,
            font=("Segoe UI", 8),
            justify="left",
            wraplength=320,
            anchor="w",
        ).pack(fill="x")

    def _limpiar_filtro_preview(self) -> None:
        self.filtro_preview.set("")
        self._aplicar_filtro_tabla()

    def _aplicar_filtro_tabla(self) -> None:
        if self.tabla_preview is None:
            return
        for item in self.tabla_preview.get_children():
            self.tabla_preview.delete(item)

        termino = self.filtro_preview.get().strip().lower()
        visibles = 0
        for nombre, ext, destino in self._filas_cache:
            if termino and termino not in nombre.lower() and termino not in ext.lower() and termino not in destino.lower():
                continue
            self.tabla_preview.insert("", tk.END, values=(nombre, ext, f"→ {destino}"))
            visibles += 1

        if self._filas_cache:
            categorias = len(self._conteo_categorias)
            if termino:
                self.resumen_preview.set(texto('filtered_summary', visible=visibles, total=len(self._filas_cache), categories=categorias))
            else:
                self.resumen_preview.set(texto('preview_summary', total=len(self._filas_cache), categories=categorias))

    def _animar_distribucion(self) -> None:
        if self._animacion_id is not None:
            self.root.after_cancel(self._animacion_id)
            self._animacion_id = None
        total = sum(self._conteo_categorias.values())
        orden = sorted(self._conteo_categorias, key=lambda k: (-self._conteo_categorias[k], k))
        destino = {k: self._conteo_categorias[k] / total for k in orden} if total else {}
        inicio = self._distribucion_visual.copy()
        claves = list(dict.fromkeys([*destino, *inicio]))
        def paso(numero):
            progreso = 1 - (1 - numero / 15) ** 3
            self._distribucion_visual = {
                k: inicio.get(k, 0) + (destino.get(k, 0) - inicio.get(k, 0)) * progreso
                for k in claves
            } if numero < 15 else destino.copy()
            self._dibujar_grafico_distribucion()
            self._animacion_id = self.root.after(16, lambda: paso(numero + 1)) if numero < 15 else None
        paso(0)

    def _dibujar_grafico_distribucion(self) -> None:
        if self.canvas_distribucion is None:
            return
        c = self.canvas_distribucion
        c.delete("all")
        ancho = max(c.winfo_width(), 300)
        if not self._conteo_categorias and not self._distribucion_visual:
            c.create_text(ancho // 2, 65, text=texto('no_pending'), fill=self.MUTED, font=("Segoe UI", 9))
            return
        items = sorted(self._conteo_categorias.items(), key=lambda kv: (-kv[1], kv[0]))
        # El último segmento agrupa categorías adicionales; la tabla conserva el detalle.
        nombres = [k for k, _ in items[:4]]
        if len(items) > 4:
            nombres.append(texto('other_categories'))
        total = sum(self._conteo_categorias.values()) or 1
        x = 10.0
        ancho_barra = ancho - 20
        c.create_rectangle(10, 12, ancho - 10, 30, fill=self.SURFACE_ALT, outline="")
        for idx, nombre in enumerate(nombres):
            if nombre == texto('other_categories'):
                cantidad = sum(v for _, v in items[4:])
                fraccion = sum(self._distribucion_visual.get(k, 0) for k, _ in items[4:])
            else:
                cantidad = self._conteo_categorias[nombre]
                fraccion = self._distribucion_visual.get(nombre, 0)
            color = self.BAR_COLORS[idx % len(self.BAR_COLORS)]
            fin = min(x + ancho_barra * fraccion, ancho - 10)
            if fin > x:
                c.create_rectangle(x, 12, fin, 30, fill=color, outline="")
            x = fin
            y = 47 + idx * 18
            c.create_rectangle(10, y - 4, 19, y + 5, fill=color, outline="")
            etiqueta = nombre if len(nombre) <= 24 else nombre[:23] + "…"
            c.create_text(25, y, text=etiqueta, anchor="w", fill=self.TEXT, font=("Segoe UI", 8))
            c.create_text(ancho - 10, y, text=f"{cantidad} · {cantidad / total:.0%}", anchor="e", fill=self.MUTED, font=("Consolas", 8))

    def _construir_automatico(self, parent: ttk.Frame) -> None:
        ttk.Label(
            parent,
            text=texto('auto_heading'),
            style="MonoTag.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            parent,
            text=texto('auto_subtitle'),
            style="Section.TLabel",
        ).pack(anchor="w", pady=(2, 6))
        ttk.Label(
            parent,
            text=texto('auto_explain'),
            style="Body.TLabel",
            wraplength=920,
        ).pack(anchor="w", pady=(0, 14))

        barra_sup = ttk.Frame(parent, style="Surface.TFrame")
        barra_sup.pack(fill="x", pady=(0, 10))

        self._perfiles_auto = {item["path"]: item.get("profile", "General") for item in cargar_configuracion()["folders"] if isinstance(item, dict) and item.get("path")}
        self.perfil_auto_var = tk.StringVar(value="General")
        ttk.Button(barra_sup, text=texto("assign"), command=self._asignar_perfil_auto, style="Soft.TButton").pack(side="right")
        self.selector_perfil_auto = ttk.Combobox(barra_sup, textvariable=self.perfil_auto_var, values=nombres_de_perfiles(), state="readonly", width=20)
        self.selector_perfil_auto.pack(side="right", padx=6)

        ttk.Button(
            barra_sup,
            text=texto('add_folder'),
            command=self._agregar_carpeta_automatica,
            style="Accent.TButton",
        ).pack(side="left", padx=(0, 8))

        ttk.Button(
            barra_sup,
            text=texto('remove_selected'),
            command=self._quitar_carpeta_automatica,
            style="Soft.TButton",
        ).pack(side="left", padx=(0, 8))

        ttk.Button(
            barra_sup,
            text=texto('test_batch'),
            command=self._probar_automatico,
            style="Soft.TButton",
        ).pack(side="left")

        lista_frame = tk.Frame(parent, bg=self.BG, highlightbackground=self.BORDER, highlightthickness=1)
        lista_frame.pack(fill="both", expand=True, pady=(0, 14))

        self.lista_carpetas = tk.Listbox(
            lista_frame,
            bg=self.BG,
            fg=self.TEXT,
            selectbackground=self.ACCENT,
            selectforeground="#0e1217" if self.tema_actual == "oscuro" else "#ffffff",
            activestyle="none",
            highlightthickness=0,
            relief="flat",
            font=("Consolas", 10),
            height=9,
        )
        self.lista_carpetas.pack(fill="both", expand=True, padx=8, pady=8)
        self.lista_carpetas.bind("<<ListboxSelect>>", self._seleccionar_perfil_auto)

        acciones = ttk.Frame(parent, style="Surface.TFrame")
        acciones.pack(fill="x")

        ttk.Button(
            acciones,
            text=texto('enable_startup'),
            command=self._guardar_y_activar,
            style="Accent.TButton",
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            acciones,
            text=texto('disable_startup'),
            command=self._desactivar_automatico,
            style="Soft.TButton",
        ).pack(side="left")

        self._refrescar_lista_carpetas()

    def _seleccionar_perfil_auto(self, _event=None) -> None:
        seleccion = self.lista_carpetas.curselection()
        if seleccion:
            ruta = self.lista_carpetas.get(seleccion[0])
            self.perfil_auto_var.set(self._perfiles_auto.get(ruta, perfil_de_carpeta(Path(ruta))))

    def _asignar_perfil_auto(self) -> None:
        seleccion = self.lista_carpetas.curselection()
        if seleccion and self.perfil_auto_var.get() in nombres_de_perfiles():
            ruta = self.lista_carpetas.get(seleccion[0])
            self._perfiles_auto[ruta] = self.perfil_auto_var.get()
            self._cargar_lista_visual(self._leer_lista_visual())
            self.lista_carpetas.selection_set(seleccion[0])
            self.estado.set(f'{ruta} — {self.perfil_auto_var.get()}')

    def _construir_reglas(self, parent: ttk.Frame) -> None:
        self.reglas_perfil_var = tk.StringVar(value=PERFIL_PREDETERMINADO)
        self.reglas_fallback_var = tk.StringVar()
        self.reglas_test_var = tk.StringVar()
        self.reglas_tipo_var = tk.StringVar(value="other")
        self.reglas_resultado_var = tk.StringVar()
        barra = ttk.Frame(parent)
        barra.pack(fill="x", pady=(0, 8))
        ttk.Label(barra, text=texto("profile")).pack(side="left")
        self.selector_reglas = ttk.Combobox(barra, textvariable=self.reglas_perfil_var, values=nombres_de_perfiles(), state="readonly", width=20)
        self.selector_reglas.pack(side="left", padx=5)
        self.selector_reglas.bind("<<ComboboxSelected>>", self._cargar_perfil_editor)
        for key, cmd in (("new", self._nuevo_perfil), ("duplicate", self._duplicar_perfil), ("import_json", self._importar_perfil_ui), ("export_json", self._exportar_perfil_ui), ("reset_preset", self._reset_perfil), ("delete_profile", self._eliminar_perfil)):
            ttk.Button(barra, text=texto(key), command=cmd).pack(side="left", padx=2)
        fila = ttk.Frame(parent)
        fila.pack(fill="x", pady=5)
        ttk.Label(fila, text=texto("fallback")).pack(side="left")
        ttk.Entry(fila, textvariable=self.reglas_fallback_var).pack(side="left", padx=6)
        ttk.Button(fila, text=texto("save_profile"), command=self._guardar_perfil).pack(side="left")
        cols = ("name", "destination", "extensions", "keywords_prefixes", "folder_types")
        self.reglas_tree = ttk.Treeview(parent, columns=cols, show="headings", selectmode="browse", height=8)
        for col in cols:
            self.reglas_tree.heading(col, text=texto(col))
            self.reglas_tree.column(col, width=150, stretch=True)
        self.reglas_tree.pack(fill="both", expand=True)
        acciones = ttk.Frame(parent)
        acciones.pack(fill="x", pady=6)
        for key, cmd in (("add_rule", lambda: self._dialogo_regla()), ("edit_rule", lambda: self._dialogo_regla(True)), ("delete_rule", self._eliminar_regla), ("up", lambda: self._mover_regla(-1)), ("down", lambda: self._mover_regla(1))):
            ttk.Button(acciones, text=texto(key), command=cmd).pack(side="left", padx=(0, 5))
        prueba = ttk.Frame(parent)
        prueba.pack(fill="x", pady=5)
        ttk.Label(prueba, text=texto("live_test")).pack(side="left")
        ttk.Entry(prueba, textvariable=self.reglas_test_var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Combobox(prueba, textvariable=self.reglas_tipo_var, values=("other", "pictures", "documents", "music", "videos"), state="readonly", width=12).pack(side="left")
        ttk.Label(prueba, textvariable=self.reglas_resultado_var).pack(side="left", padx=8)
        for var in (self.reglas_test_var, self.reglas_tipo_var, self.reglas_fallback_var):
            var.trace_add("write", self._evaluar_regla_prueba)
        self._cargar_perfil_editor()

    def _actualizar_selectores_perfil(self):
        nombres = nombres_de_perfiles()
        for selector in (self.selector_reglas, self.selector_perfil_manual, self.selector_perfil_auto):
            selector.configure(values=nombres)
        for var in (self.perfil_manual, self.perfil_auto_var):
            if var.get() not in nombres:
                var.set(PERFIL_PREDETERMINADO)

    def _cargar_perfil_editor(self, _event=None):
        perfil = obtener_perfil(self.reglas_perfil_var.get())
        self.reglas_editadas = copy.deepcopy(perfil.get("rules", []))
        self.reglas_fallback_var.set(perfil.get("fallback", "Other" if cargar_configuracion()["ui"]["language"] == "en" else texto('fallback_default')))
        self._refrescar_reglas()

    def _refrescar_reglas(self):
        self.reglas_tree.delete(*self.reglas_tree.get_children())
        for regla in self.reglas_editadas:
            self.reglas_tree.insert("", "end", values=(regla.get("name", ""), regla.get("destination", ""), ", ".join(regla.get("extensions", [])), ", ".join(regla.get("keywords", []) + regla.get("prefixes", [])), ", ".join(regla.get("folder_types", []))))
        self._evaluar_regla_prueba()

    def _indice_regla(self):
        seleccion = self.reglas_tree.selection()
        return self.reglas_tree.index(seleccion[0]) if seleccion else None

    def _mover_regla(self, direccion):
        i = self._indice_regla()
        if i is None or not 0 <= i + direccion < len(self.reglas_editadas):
            return
        self.reglas_editadas[i], self.reglas_editadas[i + direccion] = self.reglas_editadas[i + direccion], self.reglas_editadas[i]
        self._refrescar_reglas()
        self.reglas_tree.selection_set(self.reglas_tree.get_children()[i + direccion])

    def _eliminar_regla(self):
        i = self._indice_regla()
        if i is not None:
            del self.reglas_editadas[i]
            self._refrescar_reglas()

    def _evaluar_regla_prueba(self, *_args):
        if not hasattr(self, "reglas_editadas"):
            return
        nombre = self.reglas_test_var.get().strip()
        perfil = {"fallback": self.reglas_fallback_var.get(), "rules": self.reglas_editadas}
        self.reglas_resultado_var.set(categoria_por_perfil(Path(self.reglas_tipo_var.get()), Path(nombre), perfil) if nombre else "")

    def _guardar_perfil(self):
        perfil = {"fallback": self.reglas_fallback_var.get().strip(), "rules": copy.deepcopy(self.reglas_editadas)}
        if not perfil["fallback"] or not validar_perfil({"rules": [{"destination": perfil["fallback"]}]}):
            messagebox.showerror(texto("rules_tab"), texto("invalid_destination"), parent=self.root)
            return
        data = cargar_configuracion()
        data["profiles"][self.reglas_perfil_var.get()] = perfil
        guardar_configuracion(data)
        self._actualizar_selectores_perfil()
        self._refrescar_preview()
        self.estado.set(texto("saved"))

    def _crear_perfil(self, perfil):
        nombre = simpledialog.askstring(texto("profile"), texto("profile_name"), parent=self.root)
        if not nombre or not nombre.strip():
            return
        nombre = nombre.strip()
        if nombre in nombres_de_perfiles():
            messagebox.showwarning(texto("profile"), texto("profile_exists"), parent=self.root)
            return
        data = cargar_configuracion()
        data["profiles"][nombre] = copy.deepcopy(perfil)
        guardar_configuracion(data)
        self.reglas_perfil_var.set(nombre)
        self._actualizar_selectores_perfil()
        self._cargar_perfil_editor()

    def _nuevo_perfil(self):
        self._crear_perfil({"fallback": texto("fallback_default"), "rules": []})

    def _duplicar_perfil(self):
        self._crear_perfil({"fallback": self.reglas_fallback_var.get(), "rules": self.reglas_editadas})

    def _importar_perfil_ui(self):
        ruta = filedialog.askopenfilename(parent=self.root, filetypes=[("JSON", "*.json")])
        if ruta:
            try:
                data = json.loads(Path(ruta).read_text(encoding="utf-8"))
                nombre = str(data.get("name") or Path(ruta).stem)
                if nombre in nombres_de_perfiles():
                    messagebox.showwarning(texto("profile"), texto("profile_exists"), parent=self.root)
                    return
                self.reglas_perfil_var.set(importar_perfil(ruta))
                self._actualizar_selectores_perfil()
                self._cargar_perfil_editor()
            except (ValueError, OSError, AttributeError) as error:
                messagebox.showerror(texto("profile"), str(error), parent=self.root)

    def _exportar_perfil_ui(self):
        ruta = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json", filetypes=[("JSON", "*.json")])
        if ruta:
            try:
                exportar_perfil(self.reglas_perfil_var.get(), ruta)
            except OSError as error:
                messagebox.showerror(texto("profile"), str(error), parent=self.root)

    def _reset_perfil(self):
        nombre = self.reglas_perfil_var.get()
        if nombre in presets_integrados():
            data = cargar_configuracion()
            data["profiles"].pop(nombre, None)
            guardar_configuracion(data)
            self._cargar_perfil_editor()
            self._refrescar_preview()

    def _eliminar_perfil(self):
        nombre = self.reglas_perfil_var.get()
        if nombre in presets_integrados():
            return
        if not messagebox.askyesno(texto("delete_profile"), texto("confirm_delete_profile", name=nombre), parent=self.root):
            return
        data = cargar_configuracion()
        data["profiles"].pop(nombre, None)
        guardar_configuracion(data)
        self.reglas_perfil_var.set(PERFIL_PREDETERMINADO)
        self._actualizar_selectores_perfil()
        self._cargar_perfil_editor()

    def _dialogo_regla(self, editar=False):
        i = self._indice_regla() if editar else None
        if editar and i is None:
            return
        regla = copy.deepcopy(self.reglas_editadas[i]) if editar else {}
        dialogo = tk.Toplevel(self.root)
        dialogo.title(texto("edit_rule" if editar else "add_rule"))
        dialogo.transient(self.root)
        dialogo.grab_set()
        variables = {}
        for row, key in enumerate(("name", "destination", "extensions", "keywords", "prefixes")):
            ttk.Label(dialogo, text=texto(key)).grid(row=row, column=0, sticky="w", padx=8, pady=4)
            value = regla.get(key, "")
            variables[key] = tk.StringVar(value=", ".join(value) if isinstance(value, list) else value)
            ttk.Entry(dialogo, textvariable=variables[key], width=50).grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        ttk.Label(dialogo, text=texto("folder_types")).grid(row=5, column=0, sticky="nw", padx=8)
        tipos = ttk.Frame(dialogo)
        tipos.grid(row=5, column=1, sticky="w")
        checks = {}
        for tipo in ("pictures", "music", "videos", "documents", "other"):
            checks[tipo] = tk.BooleanVar(value=tipo in regla.get("folder_types", []))
            ttk.Checkbutton(tipos, text=tipo, variable=checks[tipo]).pack(side="left")
        def guardar():
            nueva = dict(regla)
            nueva.update({"name": variables["name"].get().strip(), "destination": variables["destination"].get().strip(), "extensions": [x for x in re.split(r"[,\s]+", variables["extensions"].get().strip()) if x], "keywords": [x.strip() for x in variables["keywords"].get().split(",") if x.strip()], "prefixes": [x.strip() for x in variables["prefixes"].get().split(",") if x.strip()], "folder_types": [x for x, v in checks.items() if v.get()]})
            if not nueva["name"] or not nueva["destination"] or not validar_perfil({"rules": [nueva]}):
                messagebox.showerror(texto("rules_tab"), texto("invalid_destination"), parent=dialogo)
                return
            if editar:
                self.reglas_editadas[i] = nueva
            else:
                self.reglas_editadas.append(nueva)
            self._refrescar_reglas()
            dialogo.destroy()
        ttk.Button(dialogo, text=texto("save_profile"), command=guardar).grid(row=6, column=1, sticky="e", padx=8, pady=8)
        dialogo.columnconfigure(1, weight=1)

    def _construir_temporal(self, parent: ttk.Frame) -> None:
        params = cargar_configuracion()['temp_cleanup']
        self.temp_enabled_var = tk.BooleanVar(value=params.get('enabled', False))
        self.temp_path_var = tk.StringVar(value=params.get('path', ''))
        self.temp_valid_var = tk.StringVar()
        self.temp_mode_var = tk.StringVar(value=texto('recycle') if params.get('mode') == 'recycle_bin' else texto('delete'))
        self.temp_days_var = tk.StringVar(value=str(params.get('older_than_days', 0)))
        self.temp_keep_var = tk.StringVar(value=', '.join(params.get('keep_names', ['desktop.ini'])))
        self.temp_summary_var = tk.StringVar(value=texto('items', n=0, size=formatear_tamano(0)))
        ttk.Label(parent, text=texto('temp_heading'), style='Section.TLabel').pack(anchor='w')
        ttk.Label(parent, text=texto('temp_explain'), style='Body.TLabel', wraplength=900).pack(anchor='w', pady=(2, 8))
        ttk.Checkbutton(parent, text=texto('temp_enable'), variable=self.temp_enabled_var, command=self._activar_temp_ui).pack(anchor='w')
        ruta = ttk.Frame(parent, style='Surface.TFrame')
        ruta.pack(fill='x', pady=8)
        ttk.Label(ruta, text=texto('temp_path'), style='Body.TLabel').pack(side='left', padx=(0, 8))
        ttk.Entry(ruta, textvariable=self.temp_path_var).pack(side='left', fill='x', expand=True)
        ttk.Button(ruta, text=texto('browse'), command=self._elegir_temp_ui).pack(side='left', padx=8)
        self.temp_valid_label = tk.Label(ruta, textvariable=self.temp_valid_var, bg=self.SURFACE)
        self.temp_valid_label.pack(side='left')
        self.temp_path_var.trace_add('write', self._validar_temp_ui)
        self._validar_temp_ui()
        opciones = ttk.Frame(parent, style='Surface.TFrame')
        opciones.pack(fill='x', pady=(0, 8))
        for label, variable, width in (('temp_mode', self.temp_mode_var, 25), ('days', self.temp_days_var, 8), ('keep', self.temp_keep_var, 25)):
            columna = ttk.Frame(opciones, style='Surface.TFrame')
            columna.pack(side='left', fill='x', expand=True, padx=(0, 10))
            ttk.Label(columna, text=texto(label), style='Body.TLabel').pack(anchor='w')
            if label == 'temp_mode':
                widget = ttk.Combobox(columna, textvariable=variable, values=(texto('recycle'), texto('delete')), state='readonly', width=width)
            elif label == 'days':
                widget = ttk.Spinbox(columna, textvariable=variable, from_=0, to=3650, width=width)
            else:
                widget = ttk.Entry(columna, textvariable=variable, width=width)
            widget.pack(fill='x')
        acciones = ttk.Frame(parent, style='Surface.TFrame')
        acciones.pack(fill='x', pady=(0, 8))
        for key, cmd in (('save_temp', self._guardar_temp_ui), ('preview_temp', self._previsualizar_temp_ui), ('clean_now', self._limpiar_temp_ui)):
            ttk.Button(acciones, text=texto(key), command=cmd).pack(side='left', padx=(0, 8))
        ttk.Label(acciones, textvariable=self.temp_summary_var, style='Body.TLabel').pack(side='right')
        self.temp_tree = ttk.Treeview(parent, columns=('name', 'size', 'age'), show='headings', height=5)
        for key, title in (('name', 'name'), ('size', 'size'), ('age', 'age')):
            self.temp_tree.heading(key, text=texto(title))
            self.temp_tree.column(key, width=160 if key != 'name' else 400)
        self.temp_tree.pack(fill='both', expand=True)

    def _validar_temp_ui(self, *_args) -> None:
        valido = validar_ruta_temporal(self.temp_path_var.get())
        self.temp_valid_var.set(texto('valid_folder' if valido else 'invalid_folder'))
        self.temp_valid_label.configure(fg=self.ACCENT if valido else self.AMBER)

    def _elegir_temp_ui(self) -> None:
        ruta = filedialog.askdirectory(parent=self.root)
        if ruta:
            self.temp_path_var.set(ruta)

    def _activar_temp_ui(self) -> None:
        if self.temp_enabled_var.get() and (not validar_ruta_temporal(self.temp_path_var.get()) or not messagebox.askyesno(texto('temp_heading'), texto('temp_enable_confirm'), parent=self.root)):
            self.temp_enabled_var.set(False)
            if not validar_ruta_temporal(self.temp_path_var.get()):
                messagebox.showwarning(texto('temp_heading'), texto('pick_temp'), parent=self.root)

    def _params_temp_ui(self) -> dict | None:
        if not validar_ruta_temporal(self.temp_path_var.get()):
            messagebox.showwarning(texto('temp_heading'), texto('pick_temp'), parent=self.root)
            return None
        try:
            dias = int(self.temp_days_var.get())
            if not 0 <= dias <= 3650:
                raise ValueError
        except ValueError:
            messagebox.showwarning(texto('temp_heading'), texto('invalid_number'), parent=self.root)
            return None
        return {'enabled': self.temp_enabled_var.get(), 'path': self.temp_path_var.get().strip(),
                'mode': 'recycle_bin' if self.temp_mode_var.get() == texto('recycle') else 'delete',
                'older_than_days': dias, 'keep_names': [n.strip() for n in self.temp_keep_var.get().split(',') if n.strip()]}

    def _guardar_temp_ui(self) -> None:
        params = self._params_temp_ui()
        if params is not None:
            data = cargar_configuracion()
            data['temp_cleanup'].update(params)
            try:
                guardar_configuracion(data)
                self.estado.set(texto('saved'))
            except OSError as error:
                messagebox.showerror(texto('temp_heading'), str(error), parent=self.root)

    def _previsualizar_temp_ui(self) -> None:
        self.temp_tree.delete(*self.temp_tree.get_children())
        self.temp_summary_var.set(texto('items', n=0, size=formatear_tamano(0)))
        params = self._params_temp_ui()
        if params is None:
            return
        try:
            items = previsualizar_limpieza_temporal(params)
        except OSError as error:
            messagebox.showerror(texto('temp_heading'), str(error), parent=self.root)
            return
        for nombre, size, edad in items:
            self.temp_tree.insert('', 'end', values=(nombre, formatear_tamano(size), f'{edad:.1f}'))
        self.temp_summary_var.set(texto('items', n=len(items), size=formatear_tamano(sum(i[1] for i in items))))

    def _limpiar_temp_ui(self) -> None:
        params = self._params_temp_ui()
        if params is None:
            return
        try:
            items = previsualizar_limpieza_temporal(params)
            detalle = texto('confirm_clean', n=len(items), size=formatear_tamano(sum(i[1] for i in items)), path=params['path'], mode=self.temp_mode_var.get())
            if not messagebox.askyesno(texto('temp_heading'), detalle, parent=self.root):
                return
            cantidad, size = vaciar_carpeta_temporal(params)
            self.estado.set(texto('temp_summary', n=cantidad, size=formatear_tamano(size)))
            self._previsualizar_temp_ui()
        except OSError as error:
            messagebox.showerror(texto('temp_heading'), str(error), parent=self.root)

    def _construir_ajustes(self, parent: ttk.Frame) -> None:
        startup = cargar_configuracion()['startup']
        ttk.Label(parent, text=texto('language_appearance'), style='Section.TLabel').pack(anchor='w')
        fila = ttk.Frame(parent, style='Surface.TFrame')
        fila.pack(fill='x', pady=6)
        ttk.Label(fila, text=texto('language'), style='Body.TLabel').pack(side='left', padx=(0, 8))
        self.idioma_var = tk.StringVar(value='Español' if cargar_configuracion()['ui']['language'] == 'es' else 'English')
        idioma = ttk.Combobox(fila, textvariable=self.idioma_var, values=('Español', 'English'), state='readonly', width=15)
        idioma.pack(side='left')
        idioma.bind('<<ComboboxSelected>>', self._cambiar_idioma)
        self.btn_tema_ajustes = ttk.Button(fila, text=texto('theme_light' if self.tema_actual == 'claro' else 'theme_dark'), command=self._alternar_tema)
        self.btn_tema_ajustes.pack(side='left', padx=12)
        ttk.Label(parent, text=texto('startup_behavior'), style='Section.TLabel').pack(anchor='w', pady=(10, 4))
        self.shift_var = tk.StringVar(value=str(startup.get('shift_cancel_seconds', 5)))
        self.delay_var = tk.StringVar(value=str(startup.get('run_delay_seconds', 0)))
        self.notifications_var = tk.BooleanVar(value=startup.get('notifications', True))
        self.low_priority_var = tk.BooleanVar(value=startup.get('low_priority', True))
        for key, var, maximo in (('shift_seconds', self.shift_var, 15), ('delay', self.delay_var, 60)):
            row = ttk.Frame(parent, style='Surface.TFrame')
            row.pack(fill='x', pady=2)
            ttk.Label(row, text=texto(key), style='Body.TLabel', width=38).pack(side='left')
            ttk.Spinbox(row, textvariable=var, from_=0, to=maximo, width=8).pack(side='left')
        for key, var in (('notifications', self.notifications_var), ('low_priority', self.low_priority_var)):
            ttk.Checkbutton(parent, text=texto(key), variable=var).pack(anchor='w')
        ttk.Button(parent, text=texto('save_settings'), command=self._guardar_ajustes).pack(anchor='w', pady=6)
        ttk.Label(parent, text=texto('utilities'), style='Section.TLabel').pack(anchor='w', pady=(8, 4))
        fila = ttk.Frame(parent, style='Surface.TFrame')
        fila.pack(fill='x')
        ttk.Button(fila, text=texto('open_log'), command=self._abrir_log).pack(side='left', padx=(0, 8))
        ttk.Button(fila, text=texto('open_config'), command=lambda: self._abrir_ruta(CONFIG_DIR)).pack(side='left')
        ttk.Label(parent, text=texto('about'), style='Section.TLabel').pack(anchor='w', pady=(12, 2))
        ttk.Label(parent, text=f'{NOMBRE_APP} v{APP_VERSION}  ·  {MARCA_APP}', style='Body.TLabel').pack(anchor='w')
        link = tk.Label(parent, text='https://github.com/NaniLabs/FreeSoft', bg=self.SURFACE, fg=self.ACCENT, cursor='hand2')
        link.pack(anchor='w')
        link.bind('<Button-1>', lambda _event: webbrowser.open('https://github.com/NaniLabs/FreeSoft'))

    def _cambiar_idioma(self, _event=None) -> None:
        data = cargar_configuracion()
        data['ui']['language'] = 'es' if self.idioma_var.get() == 'Español' else 'en'
        try:
            guardar_configuracion(data)
        except OSError as error:
            messagebox.showerror(texto('settings_tab'), str(error), parent=self.root)
            return
        if self._animacion_id is not None:
            self.root.after_cancel(self._animacion_id)
            self._animacion_id = None
        for widget in self.root.winfo_children():
            widget.destroy()
        self._construir_ui()
        self._actualizar_estado_inicio()
        self._actualizar_modo()
        self._refrescar_preview()

    def _guardar_ajustes(self) -> None:
        try:
            shift, delay = int(self.shift_var.get()), int(self.delay_var.get())
            if not 0 <= shift <= 15 or not 0 <= delay <= 60:
                raise ValueError
        except ValueError:
            messagebox.showwarning(texto('settings_tab'), texto('invalid_number'), parent=self.root)
            return
        data = cargar_configuracion()
        data['startup'].update(shift_cancel_seconds=shift, run_delay_seconds=delay, notifications=self.notifications_var.get(), low_priority=self.low_priority_var.get())
        try:
            guardar_configuracion(data)
            self.estado.set(texto('saved'))
        except OSError as error:
            messagebox.showerror(texto('settings_tab'), str(error), parent=self.root)

    def _abrir_ruta(self, ruta: Path) -> None:
        try:
            os.startfile(ruta)
        except OSError as error:
            messagebox.showerror(texto('utilities'), str(error), parent=self.root)

    def _abrir_log(self) -> None:
        ruta = CONFIG_DIR / 'organeyes.log'
        if ruta.exists():
            self._abrir_ruta(ruta)
        else:
            messagebox.showinfo(texto('open_log'), texto('no_log'), parent=self.root)

    def _cambiar_modo(self, nuevo_modo: str) -> None:
        self.modo.set(nuevo_modo)
        self._actualizar_modo()

    def _actualizar_estado_inicio(self) -> None:
        activo = STARTUP_VBS.exists()
        carpetas = obtener_carpetas_automaticas()
        if activo:
            self.estado_inicio.set(texto("startup_active", n=len(carpetas)))
        else:
            self.estado_inicio.set(texto('startup_inactive'))

    def _actualizar_modo(self) -> None:
        if self.frame_manual is None or self.frame_automatico is None:
            return

        for modo, marco, boton in (("manual", self.frame_manual, self.btn_tab_manual),
                ("automatico", self.frame_automatico, self.btn_tab_auto),
                ("reglas", self.frame_reglas, self.btn_tab_reglas),
                ("temporal", self.frame_temporal, self.btn_tab_temporal),
                ("ajustes", self.frame_ajustes, self.btn_tab_ajustes)):
            activo = self.modo.get() == modo
            boton.configure(bg=self.ACCENT if activo else self.SURFACE,
                fg=("#0e1217" if self.tema_actual == "oscuro" else "#ffffff") if activo else self.MUTED)
            marco.pack_forget()
            if activo:
                marco.pack(fill="both", expand=True)

    def _refrescar_preview(self) -> None:
        if self.tabla_preview is None:
            return
        for item in self.tabla_preview.get_children():
            self.tabla_preview.delete(item)

        self._filas_cache = []
        self._conteo_categorias = {}

        ruta_str = self.carpeta_manual.get().strip()
        if not ruta_str:
            self.resumen_preview.set(texto('no_folder_selected'))
            self._animar_distribucion()
            return

        ruta = Path(ruta_str).expanduser()
        if not ruta.exists() or not ruta.is_dir():
            self.resumen_preview.set(texto('invalid_path'))
            self._animar_distribucion()
            return

        filas = previsualizar_carpeta(ruta, perfil=self.perfil_manual.get())
        self._filas_cache = filas
        conteo: Counter[str] = Counter(destino for _, _, destino in filas)
        self._conteo_categorias = dict(conteo)

        if filas:
            self._aplicar_filtro_tabla()
        else:
            self.resumen_preview.set(texto('no_files'))
        self._animar_distribucion()

    def _limpiar_temp_manual(self) -> None:
        params = cargar_configuracion()["temp_cleanup"]
        ruta = params.get("path", "")
        if not validar_ruta_temporal(ruta):
            self._cambiar_modo("temporal")
            messagebox.showwarning(texto("temp_heading"), texto("pick_temp"), parent=self.root)
            return
        try:
            items = previsualizar_limpieza_temporal(params)
            size = sum(item[1] for item in items)
            if not messagebox.askyesno("Confirmar limpieza", f"Se limpiarán {len(items)} elementos ({formatear_tamano(size)}) de:\n{ruta}\n\n¿Continuar?", parent=self.root):
                return
            cantidad, liberado = vaciar_carpeta_temporal(params)
        except OSError as error:
            messagebox.showerror("Limpieza temporal", str(error), parent=self.root)
            return
        self.estado.set(f"Limpieza temporal: {cantidad} elementos, {formatear_tamano(liberado)}.")

    def _seleccionar_carpeta_manual(self) -> None:
        carpeta = filedialog.askdirectory(initialdir=self.carpeta_manual.get() or str(sugerir_carpeta_usuario()))
        if carpeta:
            self.carpeta_manual.set(carpeta)
            self.perfil_manual.set(perfil_de_carpeta(Path(carpeta)))
            self._refrescar_preview()
            self.estado.set(f"Carpeta seleccionada: {carpeta}")

    def _ejecutar_manual(self) -> None:
        ruta = Path(self.carpeta_manual.get()).expanduser()
        perfil = self.perfil_manual.get()
        filas = previsualizar_carpeta(ruta, perfil=perfil)
        if filas and not messagebox.askyesno(texto("confirm_title"),
                texto("confirm_organize", n=len(filas), folder=ruta), parent=self.root):
            return

        try:
            resumen = organizar_carpeta(ruta, perfil=perfil)
        except (FileNotFoundError, NotADirectoryError) as error:
            messagebox.showerror(texto('invalid_path_title'), str(error), parent=self.root)
            self.estado.set(texto('manual_invalid'))
            return
        except Exception as error:
            messagebox.showerror("Error", texto('unexpected_error', error=error), parent=self.root)
            self.estado.set(texto('manual_error'))
            return

        self._refrescar_preview()

        if not resumen:
            messagebox.showinfo(texto('no_changes_title'), texto('no_loose', folder=ruta), parent=self.root)
            self.estado.set(texto('no_loose_status'))
            return

        total = sum(resumen.values())
        detalle = "\n".join(f"• {nombre}: {cantidad}" for nombre, cantidad in sorted(resumen.items()))
        messagebox.showinfo(
            texto('folder_organized'),
            texto("organized_detail", total=total, folder=ruta, detail=detalle),
            parent=self.root,
        )
        self.estado.set(texto('organized_status', total=total))

    def _deshacer_manual(self) -> None:
        resultado = deshacer_ultima_organizacion()
        mensaje = texto("undo_done", **resultado)
        messagebox.showinfo(texto("undo"), mensaje, parent=self.root)
        self.estado.set(mensaje)
        self._refrescar_preview()

    def _agregar_carpeta_automatica(self) -> None:
        carpeta = filedialog.askdirectory(initialdir=str(sugerir_carpeta_usuario()))
        if not carpeta:
            return

        ruta = str(Path(carpeta).resolve())
        carpetas = self._leer_lista_visual()
        if ruta not in carpetas:
            carpetas.append(ruta)
            self._perfiles_auto[ruta] = perfil_de_carpeta(Path(ruta))
            self._cargar_lista_visual(carpetas)
            self.estado.set(texto('folder_added', folder=ruta))

    def _quitar_carpeta_automatica(self) -> None:
        if self.lista_carpetas is None:
            return

        seleccion = self.lista_carpetas.curselection()
        if not seleccion:
            return

        indice = seleccion[0]
        carpetas = self._leer_lista_visual()
        ruta = carpetas.pop(indice)
        self._perfiles_auto.pop(ruta, None)
        self._cargar_lista_visual(carpetas)
        self.estado.set(texto('folder_removed', folder=ruta))

    def _guardar_y_activar(self) -> None:
        carpetas = self._leer_lista_visual()
        if not carpetas:
            messagebox.showwarning(
                texto('no_folders'),
                texto('add_one_activate'),
                parent=self.root,
            )
            return

        data = cargar_configuracion()
        anteriores = {item["path"]: item for item in data["folders"] if isinstance(item, dict) and item.get("path")}
        data["folders"] = [{**anteriores.get(path, {}), "path": path, "profile": self._perfiles_auto.get(path, perfil_de_carpeta(Path(path)))} for path in carpetas]
        data["startup"]["enabled"] = True
        guardar_configuracion(data)
        crear_inicio_automatico()
        self._actualizar_estado_inicio()
        self.estado.set(texto('auto_saved'))
        messagebox.showinfo(
            texto('auto_enabled'),
            texto('auto_enabled_details'),
            parent=self.root,
        )

    def _desactivar_automatico(self) -> None:
        eliminar_inicio_automatico()
        data = cargar_configuracion()
        data["startup"]["enabled"] = False
        guardar_configuracion(data)
        self._actualizar_estado_inicio()
        self.estado.set(texto('auto_disabled_status'))
        messagebox.showinfo(texto('disabled'), texto('auto_removed'), parent=self.root)

    def _probar_automatico(self) -> None:
        carpetas = self._leer_lista_visual()
        if not carpetas:
            messagebox.showwarning(texto('no_folders'), texto('add_one_test'), parent=self.root)
            return

        resultados = []
        for carpeta in carpetas:
            perfil = getattr(self, "_perfiles_auto", {}).get(carpeta, perfil_de_carpeta(Path(carpeta)))
            filas = previsualizar_carpeta(carpeta, perfil=perfil)
            resultados.append(texto("batch_row", folder=carpeta, profile=perfil, total=len(filas)))
        messagebox.showinfo(texto('simulation_done'), "\n".join(resultados), parent=self.root)
        self.estado.set(texto('batch_preview_done'))

    def _refrescar_lista_carpetas(self) -> None:
        carpetas = [str(ruta) for ruta in obtener_carpetas_automaticas()]
        self._cargar_lista_visual(carpetas)

    def _leer_lista_visual(self) -> list[str]:
        if self.lista_carpetas is None:
            return []
        return list(self.lista_carpetas.get(0, tk.END))

    def _cargar_lista_visual(self, carpetas: list[str]) -> None:
        if self.lista_carpetas is None:
            return

        self.lista_carpetas.delete(0, tk.END)
        for carpeta in carpetas:
            self.lista_carpetas.insert(tk.END, carpeta)

    def run(self) -> None:
        self.root.mainloop()


def parsear_argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="OrganEyes")
    parser.add_argument("--run-auto", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--version", action="version", version=APP_VERSION)
    parser.add_argument("--clean-temp-only", action="store_true")
    parser.add_argument("--notify", action="store_true")
    return parser.parse_args(argv)


def main() -> None:
    global CONFIG_PATH, CONFIG_DIR
    args = parsear_argumentos()
    if args.config:
        CONFIG_PATH = args.config
        CONFIG_DIR = args.config.parent
    config = cargar_configuracion()
    if args.run_auto or args.clean_temp_only or args.dry_run:
        startup = config["startup"]
        if args.dry_run:
            if args.clean_temp_only or config["temp_cleanup"]["enabled"]:
                for name, size, _ in previsualizar_limpieza_temporal(config):
                    print(f"TEMP: {name} ({size} bytes)")
            if not args.clean_temp_only:
                for entry in config["folders"]:
                    for name, _, destination in previsualizar_carpeta(entry["path"]):
                        print(f"{entry['path']}: {name} -> {destination}")
            return
        if args.run_auto:
            if startup["low_priority"]:
                bajar_prioridad_proceso()
            if startup["shift_cancel_seconds"] and automatico_cancelado_por_usuario(startup["shift_cancel_seconds"]):
                return
            if startup["run_delay_seconds"]:
                time.sleep(max(0, startup["run_delay_seconds"]))
        lineas = []
        if args.clean_temp_only or config["temp_cleanup"]["enabled"]:
            ruta_temp = config.get("temp_cleanup", {}).get("path", "")
            if ruta_temp and not validar_ruta_temporal(ruta_temp):
                lineas.append(texto("invalid_temp", path=ruta_temp))
            else:
                eliminados, liberados = vaciar_carpeta_temporal(config)
                if eliminados:
                    lineas.append(texto("temp_summary", n=eliminados, size=formatear_tamano(liberados)))
                else:
                    lineas.append(texto("temp_empty"))
        if not args.clean_temp_only:
            lineas.extend(ejecutar_modo_automatico())
        for linea in lineas:
            registrar_log(linea)
        if (args.run_auto and startup["notifications"]) or args.notify:
            mostrar_notificacion(NOMBRE_APP, "\n".join(lineas[:4]) if lineas else texto("nothing"))
        return
    app = OrganEyesApp()
    app.run()


if __name__ == "__main__":
    main()
