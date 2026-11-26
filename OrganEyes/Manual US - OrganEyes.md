# OrganEyes v2 manual

Open OrganEyes on Windows. The interface has five tabs:

1. **Manual:** choose a folder or shortcut and a profile. Preview with F5, inspect the table and chart, then confirm **Organize now**. The filter only changes the view. **Undo last organization** attempts to reverse the last recorded run and skips conflicts.
2. **Automatic:** add folders, select each one and assign a profile. **Preview batch** does not move files. Save and enable to register Windows startup; disable it from this tab. Hold Shift during the cancellation window to skip one run.
3. **Rules:** select a profile. Create, duplicate, import or export profiles as JSON. Edit the fallback and add, edit, delete or reorder rules. Order matters: the first matching extension, keyword or prefix wins. Select folder types to restrict a rule; no selection applies to all contexts. The live tester shows the destination for a filename and context. **Save Profile** persists edits; reset removes a built-in preset override and deletion is limited to custom profiles.
4. **Temp cleanup:** choose a valid folder, Recycle Bin or permanent deletion, age and names to keep. Preview and confirm before cleaning. Automatic cleanup requires explicit enabling. The organization undo button does not undo cleanup.
5. **Settings:** select language and theme and configure Shift cancellation, delay, notifications and priority. Open the log or configuration folder here.

Organization does not recurse into subfolders, skips protected files and avoids overwriting names. Permanent cleanup cannot be reversed in OrganEyes. Keep backups and review previews. See the [README](README.md) for installation, CLI flags and JSON format.
