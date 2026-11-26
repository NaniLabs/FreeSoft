# Manual de OrganEyes v2

Abrí OrganEyes en Windows. La interfaz tiene cinco pestañas:

1. **Manual:** elegí una carpeta o un acceso rápido y un perfil. Simulá con F5, revisá la tabla y el gráfico y confirmá **Organizar ahora**. El filtro solo cambia la vista. **Deshacer última organización** intenta revertir el último registro y omite archivos con conflictos.
2. **Automático:** agregá carpetas, seleccioná cada una y asignale un perfil. **Probar lote ahora** solo simula. Guardá y activá para registrar el inicio con Windows; podés desactivarlo desde esta pestaña. Mantené Shift durante la ventana de cancelación para omitir una ejecución.
3. **Reglas:** seleccioná un perfil. Creá uno nuevo, duplicalo, importalo o exportalo como JSON. Editá el destino alternativo y agregá, editá, eliminá o reordená reglas. El orden importa: gana la primera coincidencia por extensión, palabra o prefijo. Marcá tipos de carpeta para limitar una regla; sin marcas se aplica a todos. El probador muestra el destino para un nombre y contexto. **Guardar perfil** persiste los cambios; restablecer elimina la personalización de un preset y eliminar se limita a perfiles personalizados.
4. **Temporal:** elegí una carpeta válida, modo papelera o eliminación permanente, antigüedad y nombres a conservar. Previsualizá y confirmá antes de limpiar. La limpieza automática debe activarse explícitamente. No se puede deshacer con el botón de organización.
5. **Ajustes:** elegí idioma y tema y configurá cancelación con Shift, demora, notificaciones y prioridad. También podés abrir el registro y la carpeta de configuración.

La organización no recorre subcarpetas, omite archivos protegidos y evita sobrescribir nombres. La limpieza permanente no es recuperable desde OrganEyes. Conservá copias y revisá las simulaciones. Para instalación, opciones de línea de comandos y formato JSON consultá [LEEME](LEEME.md).
