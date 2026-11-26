# OrganEyes

OrganEyes is a Windows desktop organizer for loose files. Preview a folder, choose a profile and organize files into destination folders without overwriting existing names. It uses the Python standard library.

## Features

- **Manual:** choose any folder, preview and filter the proposed moves, organize and undo the last recorded organization.
- **Automatic:** choose folders and profiles and register Windows startup (`--run-auto`); hold Shift during the configured cancellation window to skip a run.
- **Rules:** create, duplicate, import and export profiles; edit and reorder rules and test a filename with a folder context.
- **Temp cleanup:** select a custom path, preview eligible items and choose Recycle Bin or permanent deletion, age and names to keep.
- **Settings:** Spanish/English, light/dark theme, startup delay, notifications and priority.

## Installation

On Windows, run `OrganEyes.exe` if you have a release executable, or run the source with Python 3.12+:

```powershell
python .\OrganEyes.py
```

No third-party Python packages are required. See the [English manual](Manual%20US%20-%20OrganEyes.md) or [Spanish manual](Manual%20-%20OrganEyes.md).

## Command line

| Flag | Purpose |
| --- | --- |
| `--run-auto` | Run configured automatic folders and enabled temp cleanup. |
| `--clean-temp-only` | Run configured temp cleanup only, even if automatic cleanup is disabled. |
| `--dry-run` | Print a preview without moving or deleting items. |
| `--config PATH` | Use a different configuration file. |
| `--notify` | Show a notification for a command-line run. |
| `--version` | Print the source version. |

For example: `python OrganEyes.py --run-auto --dry-run --config C:\path\config.json`.

## Configuration and profiles

The default configuration is `%APPDATA%\OrganEyes\config.json`. Version 2 stores folder assignments, cleanup settings, startup settings, UI preferences and custom profiles. Example:

```json
{
  "config_version": 2,
  "folders": [{"path": "C:\\Users\\Example\\Downloads", "profile": "Work"}],
  "temp_cleanup": {"enabled": false, "path": "C:\\Temp", "mode": "recycle_bin", "older_than_days": 7, "keep_names": ["desktop.ini"]},
  "startup": {"enabled": false, "shift_cancel_seconds": 5, "notifications": true, "low_priority": true, "run_delay_seconds": 0},
  "ui": {"language": "en", "theme": "claro"},
  "profiles": {"Work": {"fallback": "Other", "rules": [{"name": "Reports", "destination": "Reports", "extensions": [".pdf"], "keywords": [], "prefixes": [], "folder_types": ["documents"]}]}}
}
```

An exported profile is a JSON object with `name`, `fallback` and `rules`, using the same rule shape. `extensions`, `keywords`, `prefixes`, `folder_types` and optional `aliases` are arrays of strings. Empty `folder_types` means every context. Rules are evaluated in order; a matching extension, keyword or prefix selects the first matching rule. Folder context is inferred from the folder name. Save changes before exporting.

## Safety

Organization scans only the selected folder's top level and skips hidden/system files, shortcuts, partial downloads and other protected items. Existing filenames are not overwritten. Undo uses the last recorded organization and skips conflicts; it is not a backup. Temp cleanup can permanently delete files in delete mode: inspect the preview, verify the path and keep backups. Protected paths are rejected. Recycle Bin availability depends on Windows.

## FAQ

**Why did a file go to Other?** No earlier rule matched its extension, name or folder context. Test it in Rules and check rule order.

**Why was a file skipped?** It may be hidden, protected, a shortcut, an incomplete download or inside a subfolder.

**Can I reverse cleanup?** Undo applies to the last organization, not temp cleanup. Recycle Bin items may be recoverable through Windows; permanent deletion is not undone by OrganEyes.

**How do I stop automatic runs?** Disable startup on the Automatic tab, or hold Shift during the startup cancellation window for one run.
