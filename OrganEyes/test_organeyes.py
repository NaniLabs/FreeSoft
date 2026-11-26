import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import OrganEyes as app


class OrganizacionTests(unittest.TestCase):
    def setUp(self):
        mkdir = os.mkdir
        with patch.object(tempfile._os, "mkdir", side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            self.tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        config_patch = patch.multiple(app, CONFIG_DIR=self.base, CONFIG_PATH=self.base / "config.json")
        config_patch.start()
        self.addCleanup(config_patch.stop)

    def organizar(self, nombre, casos, perfil="Personal (NaniPC)"):
        carpeta = self.base / nombre
        carpeta.mkdir()
        for archivo in casos:
            (carpeta / archivo).write_text(archivo, encoding="utf-8")
        resumen = app.organizar_carpeta(carpeta, perfil=perfil)
        for archivo, destino in casos.items():
            self.assertTrue((carpeta / destino / archivo).is_file(), (nombre, archivo, destino))
        self.assertEqual(sum(resumen.values()), len(casos))

    def test_descargas_y_fallback(self):
        casos = {"setup.exe": "Instaladores y Programas", "mod.zip": "Juegos y Mods", "pack.zip": "Archivos Comprimidos", "a.pdf": "Documentos", "a.jpg": "Imágenes", "a.mp4": "Videos", "a.mp3": "Audio", "unknown": "Otros", "mod.exe": "Instaladores y Programas"}
        for nombre in ("Descargas", "Downloads", "Custom"):
            with self.subTest(nombre=nombre):
                self.organizar(nombre, casos)

    def test_imagenes_alias_y_prioridad(self):
        casos = {"captura.jpg": "Screenshots", "img_1.png": "Fotos y Cámara", "x.jpg": "Fotos y Cámara", "chatgpt image.x": "Diseño e IA", "x.png": "Diseño e IA", "x.bin": "Otros"}
        for nombre in ("Imagenes", "Imágenes", "Pictures"):
            with self.subTest(nombre=nombre):
                self.organizar(nombre, casos)

    def test_musica_alias_y_prioridad(self):
        casos = {"audio.mp3": "Locuciones y Grabaciones", "voz.m4a": "Locuciones y Grabaciones", "pista.wav": "Pistas y Proyectos", "x.bin": "Otros"}
        for nombre in ("Musica", "Música", "Music"):
            with self.subTest(nombre=nombre):
                self.organizar(nombre, casos)

    def test_videos_alias_y_prioridad(self):
        casos = {"clip.mp4": "Captures", "pelicula.mp4": "Proyectos y Ediciones", "x.bin": "Otros"}
        for nombre in ("Videos", "Vídeos"):
            with self.subTest(nombre=nombre):
                self.organizar(nombre, casos)

    def test_documentos_y_carpetas_existentes(self):
        casos = {"final.pdf": "Académico", "curso.skill": "Académico", "carta.pdf": "Documentos Personales", "pack.zip": "Archivos Comprimidos", "x.bin": "Otros"}
        self.organizar("Documentos", casos)
        carpeta = self.base / "Documents"
        carpeta.mkdir()
        (carpeta / "Academico").mkdir()
        (carpeta / "Documentos personales Nani").mkdir()
        (carpeta / "práctica.txt").touch()
        (carpeta / "carta.txt").touch()
        app.organizar_carpeta(carpeta, perfil="Personal (NaniPC)")
        self.assertTrue((carpeta / "Academico" / "práctica.txt").exists())
        self.assertTrue((carpeta / "Documentos personales Nani" / "carta.txt").exists())

    def test_ignorados_no_recursion_y_colision(self):
        carpeta = self.base / "Descargas"
        carpeta.mkdir()
        ignorados = ["desktop.ini", "Desktop (1).ini", "thumbs.db", ".DS_Store", ".oculto", "~$doc.docx", "x.lnk", "x.url", "x.webloc", "x.crdownload", "x.part", "x.parts", "x.tmp", "x.temp", "x.partial", "x.opdownload", "x.download", "x.lock", "x.lck"]
        for nombre in ignorados:
            (carpeta / nombre).touch()
        destino = carpeta / "Documentos"
        destino.mkdir()
        (destino / "a.txt").write_text("original")
        (carpeta / "a.txt").write_text("nuevo")
        (destino / "sin_mover.exe").touch()
        app.organizar_carpeta(carpeta, perfil="Personal (NaniPC)")
        self.assertEqual((destino / "a.txt").read_text(), "original")
        self.assertEqual((destino / "a (1).txt").read_text(), "nuevo")
        self.assertTrue((destino / "sin_mover.exe").exists())
        self.assertTrue(all((carpeta / n).exists() for n in ignorados))

    def test_undo_roundtrip(self):
        folder = self.base / "Downloads"
        folder.mkdir()
        (folder / "a.txt").write_text("hello")
        app.organizar_carpeta(folder, perfil="Personal (NaniPC)")
        app.deshacer_ultima_organizacion()
        self.assertEqual((folder / "a.txt").read_text(), "hello")
        self.assertFalse((folder / "Documentos").exists())

    def test_atributos_oculto_y_sistema(self):
        archivo = self.base / "test.txt"
        archivo.touch()
        for atributo in (stat.FILE_ATTRIBUTE_HIDDEN, stat.FILE_ATTRIBUTE_SYSTEM):
            with self.subTest(atributo=atributo), patch.object(app.os, "stat", wraps=os.stat) as mock_stat:
                real_stat = os.stat(archivo)
                def fake_stat(path, *args, **kwargs):
                    if Path(path) == archivo and kwargs.get("follow_symlinks") is False:
                        return type("Atributos", (), {"st_file_attributes": atributo, "st_mode": real_stat.st_mode})()
                    return real_stat
                mock_stat.side_effect = fake_stat
                self.assertTrue(app.debe_ignorar_archivo(archivo))

    def test_bloqueado_durante_movimiento(self):
        carpeta = self.base / "Descargas"
        carpeta.mkdir()
        (carpeta / "bloqueado.txt").touch()
        (carpeta / "libre.pdf").touch()
        original = app.os.rename
        def mover(origen, destino):
            if str(origen).endswith("bloqueado.txt"):
                raise PermissionError("ocupado")
            return original(origen, destino)
        with patch.object(app.os, "rename", side_effect=mover):
            self.assertEqual(app.organizar_carpeta(carpeta, perfil="Personal (NaniPC)"), {"Documentos": 1})
        self.assertTrue((carpeta / "bloqueado.txt").exists())

    def test_symlink_no_se_mueve(self):
        archivo = self.base / "archivo.txt"
        archivo.touch()
        enlace = self.base / "enlace.txt"
        try:
            enlace.symlink_to(archivo)
        except OSError:
            self.skipTest("Crear enlaces simbólicos no está permitido")
        self.assertTrue(app.debe_ignorar_archivo(enlace))

    def test_inicio_vbs_y_limpieza_legacy(self):
        inicio = self.base / "Startup"
        inicio.mkdir()
        bat, vbs = inicio / "OrganEyes.bat", inicio / "OrganEyes.vbs"
        bat.touch()
        with patch.multiple(app, STARTUP_DIR=inicio, STARTUP_BAT=bat, STARTUP_VBS=vbs):
            app.crear_inicio_automatico()
            self.assertFalse(bat.exists())
            contenido = vbs.read_text(encoding="utf-8")
            self.assertIn('Set WshShell = CreateObject("WScript.Shell")', contenido)
            self.assertIn('--run-auto", 0, False', contenido)
            bat.touch()
            app.eliminar_inicio_automatico()
            self.assertFalse(bat.exists())
            self.assertFalse(vbs.exists())

    def test_limpieza_temporal_continua_tras_error(self):
        carpeta = self.base / "temp"
        carpeta.mkdir()
        for nombre in ("desktop.ini", "bloqueado", "libre"):
            (carpeta / nombre).touch()
        original_path, original_unlink = app.Path, Path.unlink
        def unlink(path, *args, **kwargs):
            if path.name == "bloqueado":
                raise PermissionError("ocupado")
            return original_unlink(path, *args, **kwargs)
        with patch.object(Path, "unlink", unlink):
            app.vaciar_carpeta_temporal({"path": str(carpeta)})
        self.assertTrue((carpeta / "desktop.ini").exists())
        self.assertTrue((carpeta / "bloqueado").exists())
        self.assertFalse((carpeta / "libre").exists())

    def test_tema_alterna_persiste_y_preserva_carpetas(self):
        config = self.base / "config.json"
        config.write_text('{"carpetas_automaticas": ["ejemplo"]}', encoding="utf-8")
        with patch.multiple(app, CONFIG_DIR=self.base, CONFIG_PATH=config), \
             patch.object(app, "sugerir_carpeta_usuario", return_value=self.base):
            ventana = app.OrganEyesApp()
            self.addCleanup(ventana.root.destroy)
            self.assertEqual(ventana.tema_actual, "oscuro")
            ventana._alternar_tema()
            self.assertEqual(ventana.tema_actual, "claro")
            self.assertEqual(ventana.btn_tema.cget("text"), "Tema: Claro")
            self.assertEqual(ventana.canvas_distribucion.cget("background"), "#f4f6f8")
            self.assertEqual(app.cargar_configuracion()["tema"], "claro")
            app.guardar_configuracion(["otra"])
            self.assertEqual(app.cargar_configuracion()["carpetas_automaticas"], ["otra"])
            self.assertEqual(app.cargar_configuracion()["ui"]["theme"], "claro")
            ventana2 = app.OrganEyesApp()
            self.addCleanup(ventana2.root.destroy)
            self.assertEqual(ventana2.tema_actual, "claro")
            ventana2._alternar_tema()
            self.assertEqual(app.cargar_configuracion()["tema"], "oscuro")

    def test_animacion_distribucion_reemplaza_actualizacion_pendiente(self):
        with patch.multiple(app, CONFIG_DIR=self.base, CONFIG_PATH=self.base / "config.json"), \
             patch.object(app, "sugerir_carpeta_usuario", return_value=self.base):
            ventana = app.OrganEyesApp()
            self.addCleanup(ventana.root.destroy)
            ventana._conteo_categorias = {"Documentos": 3, "Audio": 1}
            ventana._animar_distribucion()
            ventana._conteo_categorias = {"Audio": 2}
            ventana._animar_distribucion()
            ventana.root.after(1500, ventana.root.quit)
            ventana.root.mainloop()
            self.assertIsNone(ventana._animacion_id)
            self.assertEqual(ventana._distribucion_visual, {"Audio": 1.0})

    def test_auto_limpia_sin_configuracion(self):
        with patch.object(app.sys, "argv", ["OrganEyes.py", "--run-auto"]), patch.object(app, "automatico_cancelado_por_usuario", return_value=False), patch.object(app, "obtener_carpetas_automaticas", return_value=[]), patch.object(app, "vaciar_carpeta_temporal", return_value=(0, 0)) as limpiar, patch.object(app, "registrar_log"), patch.object(app, "mostrar_notificacion"):
            app.main()
            limpiar.assert_not_called()


if __name__ == "__main__":
    unittest.main()

class ConfigV2Tests(unittest.TestCase):
    def test_defaults_and_migration(self):
        mkdir = os.mkdir
        with patch.object(tempfile._os, 'mkdir', side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            temporary = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temporary.cleanup)
        if True:
            path = Path(temporary.name) / 'config.json'
            with patch.object(app, 'CONFIG_PATH', path):
                self.assertEqual(app.cargar_configuracion()['config_version'], 2)
                path.write_text('{"carpetas_automaticas": ["abc"], "tema": "claro"}', encoding='utf-8')
                data = app.cargar_configuracion()
                self.assertEqual(data['folders'][0]['path'], 'abc')
                self.assertEqual(data['ui']['theme'], 'claro')
                self.assertEqual(data['tema'], 'claro')
                path.write_text('{broken', encoding='utf-8')
                self.assertFalse(app.cargar_configuracion()['temp_cleanup']['enabled'])
    def test_cleanup_uses_config_and_age(self):
        mkdir = os.mkdir
        with patch.object(tempfile._os, 'mkdir', side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            temporary = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        for name in ('old', 'new', 'desktop.ini'):
            (directory / name).write_text('x')
        os.utime(directory / 'old', (1, 1))
        params = {'path': str(directory), 'older_than_days': 2, 'mode': 'delete', 'keep_names': ['desktop.ini']}
        self.assertEqual(app.vaciar_carpeta_temporal(params), (1, 1))
        self.assertTrue((directory / 'new').exists())
        self.assertTrue((directory / 'desktop.ini').exists())
    def test_cli_parses_and_dry_run_does_not_move(self):
        self.assertTrue(app.parsear_argumentos(['--run-auto', '--dry-run']).dry_run)
        mkdir = os.mkdir
        with patch.object(tempfile._os, 'mkdir', side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            temporary = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        (directory / 'sample.txt').write_text('x')
        config = directory / 'config.json'
        app.guardar_configuracion({'folders': [{'path': str(directory), 'profile': 'General'}]}, config)
        with patch.object(app.sys, "argv", ["OrganEyes.py", "--run-auto", "--dry-run", "--config", str(config)]):
            app.main()
        self.assertTrue((directory / 'sample.txt').exists())

    def test_validar_ruta_temporal_seguridad(self):
        mkdir = os.mkdir
        with patch.object(tempfile._os, 'mkdir', side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            temporary = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temporary.cleanup)
        segura = Path(temporary.name) / "subtemp"
        segura.mkdir()
        self.assertTrue(app.validar_ruta_temporal(segura))
        self.assertFalse(app.validar_ruta_temporal(""))
        self.assertFalse(app.validar_ruta_temporal("relativa/ruta"))
        self.assertFalse(app.validar_ruta_temporal(Path(segura.anchor)))
        self.assertFalse(app.validar_ruta_temporal(Path.home()))
        for env_name in ("WINDIR", "ProgramFiles", "ProgramData"):
            val = os.environ.get(env_name)
            if val and Path(val).exists():
                self.assertFalse(app.validar_ruta_temporal(val), env_name)

    def test_presets_i18n_y_import_export(self):
        self.assertEqual(set(app.TEXTOS["es"].keys()), set(app.TEXTOS["en"].keys()))
        gen_es = app.preset_general("es")
        gen_en = app.preset_general("en")
        self.assertEqual(app.categoria_por_perfil(Path("Downloads"), Path("setup.exe"), gen_es), "Instaladores")
        self.assertEqual(app.categoria_por_perfil(Path("Downloads"), Path("setup.exe"), gen_en), "Installers")
        mkdir = os.mkdir
        with patch.object(tempfile._os, 'mkdir', side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            temporary = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temporary.cleanup)
        tdir = Path(temporary.name)
        cfg = tdir / "config.json"
        exported = tdir / "perfil.json"
        with patch.multiple(app, CONFIG_DIR=tdir, CONFIG_PATH=cfg):
            app.exportar_perfil("General", exported)
            nombre = app.importar_perfil(exported, nombre="MiPerfil")
            self.assertEqual(nombre, "MiPerfil")
            self.assertIn("MiPerfil", app.nombres_de_perfiles())
            invalido = tdir / "bad.json"
            invalido.write_text('{"rules": "no"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                app.importar_perfil(invalido)

    def test_clean_temp_only_flag(self):
        mkdir = os.mkdir
        with patch.object(tempfile._os, 'mkdir', side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            temporary = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temporary.cleanup)
        tdir = Path(temporary.name)
        target = tdir / "temp_target"
        target.mkdir()
        (target / "basura.tmp").write_text("bye", encoding="utf-8")
        (target / "desktop.ini").write_text("keep", encoding="utf-8")
        cfg = tdir / "config.json"
        app.guardar_configuracion({"temp_cleanup": {"enabled": False, "path": str(target), "mode": "delete", "older_than_days": 0, "keep_names": ["desktop.ini"]}}, cfg)
        with patch.multiple(app, CONFIG_DIR=tdir, CONFIG_PATH=cfg), \
             patch.object(app.sys, "argv", ["OrganEyes.py", "--clean-temp-only", "--config", str(cfg)]):
            app.main()
        self.assertFalse((target / "basura.tmp").exists())
        self.assertTrue((target / "desktop.ini").exists())


class InterfazSeguridadTests(unittest.TestCase):
    def test_tabs_idiomas_y_preview_temporal(self):
        mkdir = os.mkdir
        with patch.object(tempfile._os, 'mkdir', side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            temporary = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        target = base / 'target'
        target.mkdir()
        (target / 'sample.txt').write_text('hello')
        with patch.multiple(app, CONFIG_DIR=base, CONFIG_PATH=base / 'config.json'), \
             patch.object(app, 'sugerir_carpeta_usuario', return_value=base):
            self.assertEqual(app.TEXTOS['es'].keys(), app.TEXTOS['en'].keys())
            for language in ('es', 'en'):
                data = app.cargar_configuracion()
                data['ui']['language'] = language
                app.guardar_configuracion(data)
                ventana = app.OrganEyesApp()
                try:
                    for mode in ('manual', 'automatico', 'reglas', 'temporal', 'ajustes'):
                        ventana._cambiar_modo(mode)
                        self.assertEqual(ventana.modo.get(), mode)
                    ventana.temp_path_var.set(str(target))
                    with patch.object(app.messagebox, 'showwarning'):
                        ventana._previsualizar_temp_ui()
                    self.assertEqual(len(ventana.temp_tree.get_children()), 1)
                    ventana.temp_path_var.set(str(Path.home()))
                    with patch.object(app.messagebox, 'showwarning'):
                        ventana._previsualizar_temp_ui()
                    self.assertEqual(len(ventana.temp_tree.get_children()), 0)
                    self.assertFalse(app.validar_ruta_temporal(Path.home()))
                finally:
                    for after_id in ventana.root.tk.call('after', 'info'):
                        ventana.root.after_cancel(after_id)
                    ventana.root.destroy()

    def test_perfil_automatico_y_cambio_idioma(self):
        mkdir = os.mkdir
        with patch.object(tempfile._os, 'mkdir', side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            temporary = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        with patch.multiple(app, CONFIG_DIR=base, CONFIG_PATH=base / 'config.json'), \
             patch.object(app, 'sugerir_carpeta_usuario', return_value=base), \
             patch.object(app, 'crear_inicio_automatico'), patch.object(app.messagebox, 'showinfo'):
            ventana = app.OrganEyesApp()
            try:
                ventana._cargar_lista_visual([str(base)])
                ventana.lista_carpetas.selection_set(0)
                ventana.perfil_auto_var.set('General')
                ventana._asignar_perfil_auto()
                ventana._guardar_y_activar()
                self.assertEqual(app.cargar_configuracion()['folders'][0]['profile'], 'General')
                ventana._cambiar_modo('ajustes')
                ventana.idioma_var.set('English')
                ventana._cambiar_idioma()
                self.assertEqual(app.cargar_configuracion()['ui']['language'], 'en')
                self.assertEqual(ventana.btn_tab_ajustes.cget('text'), 'Settings')
                self.assertEqual(ventana._perfiles_auto[str(base)], 'General')
            finally:
                for after_id in ventana.root.tk.call('after', 'info'):
                    ventana.root.after_cancel(after_id)
                ventana.root.destroy()

    def test_preview_y_organizacion_usan_perfil_seleccionado(self):
        ventana = app.OrganEyesApp.__new__(app.OrganEyesApp)
        ventana.root = None
        ventana.carpeta_manual = unittest.mock.Mock(get=lambda: str(Path.cwd()))
        ventana.perfil_manual = unittest.mock.Mock(get=lambda: "Mi perfil")
        ventana.estado = unittest.mock.Mock()
        ventana._refrescar_preview = unittest.mock.Mock()
        with patch.object(app, "previsualizar_carpeta", return_value=[("a.txt", ".txt", "Docs")]) as preview, \
             patch.object(app, "organizar_carpeta", return_value={}) as organizar, \
             patch.object(app.messagebox, "askyesno", return_value=True), \
             patch.object(app.messagebox, "showinfo"):
            ventana._ejecutar_manual()
        self.assertEqual(preview.call_args.kwargs["perfil"], "Mi perfil")
        self.assertEqual(organizar.call_args.kwargs["perfil"], "Mi perfil")

    def test_prueba_automatica_solo_previsualiza(self):
        ventana = app.OrganEyesApp.__new__(app.OrganEyesApp)
        ventana.root = None
        ventana.estado = unittest.mock.Mock()
        ventana._leer_lista_visual = lambda: ["carpeta"]
        with patch.object(app, "perfil_de_carpeta", return_value="General"), \
             patch.object(app, "previsualizar_carpeta", return_value=[("a.txt", ".txt", "Docs")]) as preview, \
             patch.object(app, "ejecutar_modo_automatico") as ejecutar, \
             patch.object(app, "guardar_configuracion") as guardar, \
             patch.object(app.messagebox, "showinfo"):
            ventana._probar_automatico()
        preview.assert_called_once()
        ejecutar.assert_not_called()
        guardar.assert_not_called()

    def test_limpieza_requiere_confirmacion(self):
        ventana = app.OrganEyesApp.__new__(app.OrganEyesApp)
        ventana.root = None
        ventana.estado = unittest.mock.Mock()
        with patch.object(app, "cargar_configuracion", return_value={"temp_cleanup": {"path": "temp"}}), \
             patch.object(app, "validar_ruta_temporal", return_value=True), \
             patch.object(app, "previsualizar_limpieza_temporal", return_value=[("a", 2, 1)]), \
             patch.object(app.messagebox, "askyesno", return_value=False), \
             patch.object(app, "vaciar_carpeta_temporal") as limpiar:
            ventana._limpiar_temp_manual()
        limpiar.assert_not_called()



class RulesEditorTests(unittest.TestCase):
    def test_editor_load_reorder_and_live_test(self):
        mkdir = os.mkdir
        with patch.object(tempfile._os, "mkdir", side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            temporary = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        with patch.multiple(app, CONFIG_DIR=base, CONFIG_PATH=base / "config.json"), patch.object(app, "sugerir_carpeta_usuario", return_value=base):
            ventana = app.OrganEyesApp()
            try:
                self.assertTrue(ventana.reglas_editadas)
                ventana._dialogo_regla()
                dialog = next(w for w in ventana.root.winfo_children() if isinstance(w, app.tk.Toplevel))
                entries = [w for w in dialog.winfo_children() if isinstance(w, app.ttk.Entry)]
                entries[0].insert(0, 'New rule')
                entries[1].insert(0, 'New destination')
                entries[2].insert(0, '.new, .extra')
                next(w for w in dialog.winfo_children() if isinstance(w, app.ttk.Button)).invoke()
                self.assertEqual(ventana.reglas_editadas[-1]['extensions'], ['.new', '.extra'])
                ventana.reglas_editadas = [{"name": "A", "destination": "A", "extensions": [".txt"]}, {"name": "B", "destination": "B", "extensions": [".txt"]}]
                ventana._refrescar_reglas()
                ventana.reglas_tree.selection_set(ventana.reglas_tree.get_children()[1])
                ventana._mover_regla(-1)
                ventana.reglas_test_var.set("file.txt")
                self.assertEqual(ventana.reglas_resultado_var.get(), "B")
                ventana._guardar_perfil()
                self.assertEqual(app.obtener_perfil("General")["rules"][0]["name"], "B")
            finally:
                ventana.root.destroy()

    def test_english_labels(self):
        mkdir = os.mkdir
        with patch.object(tempfile._os, "mkdir", side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            temporary = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        with patch.multiple(app, CONFIG_DIR=base, CONFIG_PATH=base / "config.json"), patch.object(app, "sugerir_carpeta_usuario", return_value=base):
            config = app.cargar_configuracion()
            config["ui"]["language"] = "en"
            app.guardar_configuracion(config)
            ventana = app.OrganEyesApp()
            try:
                self.assertEqual(ventana.btn_tab_reglas.cget("text"), "Rules")
                self.assertEqual(ventana.reglas_tree.heading("destination")["text"], "Destination")
                self.assertEqual(ventana.tabla_preview.heading('extension')['text'], 'EXTENSION')
                self.assertTrue(ventana.btn_tema.cget("text").startswith("Theme:"))
            finally:
                ventana.root.destroy()
