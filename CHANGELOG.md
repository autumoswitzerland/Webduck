# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.2.0] - 2026-12-06

This is a convenience and X-Mas release focused on internationalization, UI
polish, and small fixes.

### Added
- **Full UI translations for French, Italian, and Spanish**: New `fr`, `it`,
  and `es` locale catalogs (`messages.po`/`messages.mo`) covering all existing
  UI strings.
- **Language switcher in header**: Logged-in users can switch the UI language
  from the header menu without logging out. The selected language is stored in
  the user session and the page reloads to apply translations consistently.
- **Theme toggle**: A header button switches between violet (default) and gray
  UI themes. The selection is persisted in user storage.
- **Keyboard shortcut help in SQL editor**: A small keyboard button opens a
  shortcut dialog (Alt+Enter, Alt+Up/Down) while keeping the existing inline
  hint.
- **Query history delete button**: Each history entry can now be removed with a
  small delete button next to it, without editing files by hand.

### Changed
- **Login language persistence**: The selected login language is preserved
  across logout. Logout still clears auth/session data (`token`, `username`,
  flash, etc.) but keeps the explicit `language` preference.
- **UI/mobile fine-tuning**: Various small layout, spacing, icon, dialog, and
  responsive improvements across the UI.
- **Centralized UI styles**: Page and inline CSS moved into a single
  `src/webduck/static/webduck.css` (sectioned by tab, English comments), loaded
  once at startup via `ui.add_css(..., shared=True)`. Scattered `ui.add_css`
  calls and inline style attributes were removed in favor of shared classes.
- **Icon configuration**: The application icon is no longer read from
  `webduck.yaml` / config. It is now a fixed code-level setting in
  `src/webduck/pages/context.py` (`icon = "icon.png"`). Existing `icon:` keys
  in user YAML files are ignored.
- **Config `version` key removed from YAML templates**: The stale `version`
  field was removed from `webduck.yaml` / `webduck-dev.yaml`. It had no effect;
  WebDuck always takes the actual version from the package/`pyproject.toml`.

### Fixed
- **Browse inline editing**: Parameterized column types such as `DECIMAL(12,2)`
  and `VARCHAR(n)` are now editable. Decimal input accepts both `.` and `,`
  (comma is normalized before saving).
- **i18n format fallback**: Broken translation format strings no longer break
  the UI. On formatting errors, WebDuck logs a warning and falls back to the
  default `msgid` formatted with the same arguments (or a plain fallback).
- **Translated row count**: Fixed missing `%d` placeholders in Italian,
  Spanish, and French `total_rows` translations that caused a browse error.
- **Browse object labels**: The object detail header in Browse now shows
  translated singular type labels (e.g. `Tabelle: ...` / `Table: ...`) aligned
  with the object tree terminology.
- **External links**: API, Docs, Website, GitHub, and Donate now use real
  links, so new tabs are no longer blocked as popups (e.g. in Safari).
- **Drawer toggle**: The header menu button now toggles the drawer of its own
  browser tab; previously it could toggle the drawer of whichever tab or
  browser loaded a page last.
- **Query history duplicates**: Entries that differ only in leading or trailing
  whitespace (e.g. a trailing newline) are now treated as the same query.
  Stored queries are trimmed at the edges and existing duplicates are
  collapsed; other formatting differences stay separate by design and can be
  removed with the new per-entry delete button (see Added).
- **Empty states**: Clearer empty-state messages in Browse (no
  project/database selected, no database objects, select an object), Projects
  (no projects hint), Import/Export (no projects/tables available), and Query
  (no projects, no rows found without rendering an empty result table).

## [2.1.0] - 2026-12-01

This release was triggered by a security issue reported by [Chryui](http://github.com/Cherry7593):
WebDuck did not provide a per-database control for DuckDB external file/URL
access. SQL file operations could therefore be used where external access should
not be allowed. WebDuck 2.1.0 adds an external access lock: existing databases
keep their legacy behavior unless explicitly changed, while new and newly
discovered databases are locked by default. The lock can be managed in the GUI
and via the admin API.

### Added
- **Per-database external access lock**: Each database can block DuckDB external
  file/URL access independently of write protection. The setting is stored in
  `data/<project>/.project.json` as `databases.<db>.external_access` (boolean).
  - **Web UI**: New icon toggle next to write protection in the Projects view
    (`public_off`, amber when external access is locked/disabled).
  - **Admin API**: `PUT /admin/projects/{project}/databases/{db}/external-access`
    with body `{"enabled": true|false}`.
- **Clear blocked-access errors**: When external access is blocked, the Web UI
  shows a targeted notification/message instead of a raw DuckDB error. The REST
  API returns a clean JSON error with HTTP `403` and
  `detail="External file access is disabled for this database."`
  (query responses also include `error_code="external_access_blocked"`).
- **Configurable REST import/export root**: `server.import_export_root` in
  `webduck.yaml` defines the allowed root for caller-supplied REST
  import/export server paths. Empty/default means `data_dir`.

### Changed
- **Default behavior for external access**:
  - **New databases created by WebDuck**: external access is explicitly locked
    (`external_access=false`, DuckDB `enable_external_access=false`).
  - **Existing databases without an explicit setting** (pre-2.1.0 behavior):
    keep legacy behavior on first 2.1.0 access/migration — external access
    remains enabled (`true`). WebDuck marks the project as migrated with
    `_external_access_migrated` in `.project.json`.
  - **Newly discovered database files after migration** (a `.duckdb` file
    appears in the project directory without an explicit setting): treated as
    locked (`external_access=false`) by default.
  - An explicit `external_access` setting is always respected.
- **REST server-path validation**: Caller-supplied import/export paths for REST
  endpoints must resolve inside `server.import_export_root`. If the configured
  root is empty, the allowed root is `data_dir`. Paths outside the root are
  rejected with HTTP `403`. This applies to REST caller-supplied server paths;
  the Web UI continues to use managed upload/download temp files.

### Fixed
- **DML affected-row count:** Multi-row `INSERT/UPDATE/DELETE/COPY` results no
  longer report `1` affected row. DuckDB `Count` result sets are now
  interpreted as affected-row counts (while real `SELECT ... Count ...`
  results remain normal result sets).

### Security
- **DuckDB external access enforcement**: `enable_external_access` is set on
  relevant DuckDB connections according to the per-database setting. When
  locked, file/URL operations such as `COPY`, `read_csv_auto()`,
  `read_parquet()`, `read_json_auto()`, `read_text()`, and `ATTACH` are
  blocked. SQL editor/console, SQL upload, GUI import/export, and REST
  query/write/import/export paths respect this setting; there is no bypass.
- **Independent controls**: External access lock is independent of write
  protection. A database can be read-only, external-access-locked, both, or
  neither.
- **Maintenance operations remain available**: Internal maintenance operations,
  including database compaction, continue to work even when external access is
  locked.

## [2.0.0] - 2026-11-27

### Changed
- Require DuckDB 2.0 LTS (`duckdb>=2.0,<2.1`) instead of DuckDB 1.x. WebDuck has been
  tested against DuckDB 2.0.0 and 2.0.1; the REST API, web UI and configuration
  format are unchanged.
- Existing DuckDB 1.x database files remain readable. DuckDB 2.0 opens them
  without conversion and keeps their original storage version when writing to
  them, so they stay readable by WebDuck 1.5.x.
- Databases created by WebDuck 2.0 use DuckDB storage version 69. Compaction
  rebuilds the database file, so compacting an older database upgrades it to
  the 2.0 format and it can no longer be opened by WebDuck 1.5.x.
- On Linux x86_64, DuckDB 2.0 wheels require AVX2. Docker inherits the host
  CPU, so AVX1-only hosts cannot run WebDuck 2.0; WebDuck 1.5.x remains the
  compatibility line for those systems. macOS x86_64 and arm64 are unaffected.

## [1.5.0] - 2026-08-13

### Added
- Per-database write protection: a database can be locked to read-only via a
  new icon button in the projects view (amber when active) or the REST API
  (`PUT /admin/projects/{project}/databases/{db}/write-protection`). Write
  protection is   independent of passwords — passwords control *who* may access
  a database, the flag controls *what* may be done to its data. Protected
  databases are always opened read-only by the storage engine, so SQL
  DML/DDL and imports are rejected; reads and exports still work. Compaction
  and password management remain available — they are maintenance
  operations, not data writes.
  The flag is stored in `data/<project>/.project.json`.

## [1.4.0] - 2026-08-05

### Added
- Trash (soft delete): deleting a database or project from the web UI no
  longer removes it for good — the item is moved to a trash directory
  (`<data_dir>/trash/`) and can be restored from a new dedicated Trash page
  (drawer entry "Trash"). Restoring into an occupied name asks the user and,
  on "Continue", moves the existing live object into the trash itself so
  nothing is ever permanently deleted. Missing parent projects are recreated
  automatically. Emptying the trash is destructive and guarded by a
  confirmation dialog. Deleting a database also removes its stored API
  password, so a restored database starts without credentials and the admin
  must set a new password. The REST API (`/db/*`, `/admin/*`) is unchanged —
  REST deletes remain permanent. Trashed projects list their contained
  databases on the Trash page.
- Database compression ("compact") in the Web UI: each database can be
  compacted via a dedicated button, reclaiming space DuckDB leaves behind
  after updates/deletes. Handles foreign keys correctly by copying tables in
  FK dependency order (duckdb#16785/#24215) and self-referential foreign keys
  row-by-row (duckdb#7168); shows a hint when nothing could be reclaimed.
- Icon buttons replace the text buttons in the projects view for deleting a
  database or project and for creating a project or database (tooltips
  retained).
- Query history: the SQL editor stores the last 20 successful queries per
  user, project and database. Recall them with Alt+Up/Alt+Down (shell-style)
  or via the history panel below the editor; duplicates move to the top
  instead of piling up, and running queries with Alt+Enter is supported.
- Database size display in the projects view: the file size is shown next to
  each database name, formatted with decimal units so it matches file
  managers like the macOS Finder and Windows Explorer.
- Dashboard landing page: four stat cards (server online, projects, databases,
  trash with object count), a live traffic monitor showing REST API database
  accesses per minute (rolling 60-second window) plus active UI sessions, and
  a storage overview table with per-project sizes and a trash line. The
  traffic counter only counts authenticated database API calls (query, write,
  tables, import, export) — GUI, admin and metadata endpoints are excluded.
- `webduck user` CLI command group for managing admin users on an existing
  data directory: `webduck user add <name> <password>`, `webduck user list`
  and `webduck user delete <name>`. Deleting the last remaining admin user
  asks for confirmation first (an admin can always be recreated via
  `webduck init`). `user delete` also removes the deleted user's stored
  preferences and query history. There is no role concept yet — every user
  is an admin.
- Startup sweep for stale query history: on server start, history entries
  whose project/database no longer exists — and is not in the trash either —
  are removed. This catches objects deleted before the targeted cleanup
  existed or removed directly on the server. History for live or restorable
  objects is never touched.
- Permanent delete of individual trash entries: each entry in the trash can
  be deleted for good (with confirmation) in addition to emptying the whole
  trash.

### Changed
- The project name `trash` is reserved for the soft-delete trash directory
  since 1.4.0; upgrading installations that already have a project named
  `trash` no longer list it as a project.
- Query history is now removed in a targeted way only when a project/database
  is permanently deleted — periodic pruning was removed. Final deletes
  (permanent delete in the trash, emptying the trash, REST hard-delete) clean
  up the affected history entries; deleting a user removes their preferences
  and query history.
- Deleted users are blocked in the Web UI immediately: page guards and action
  handlers re-check that the logged-in user still exists and redirect to the
  login page otherwise. The REST API is unchanged.

### Fixed
- Success toasts on the projects and trash pages were wiped by the
  immediate page reload after the action (create/delete project or database,
  set password, restore, empty trash) and were never visible. The message is
  now queued in the user session and shown once after the reloaded page has
  rendered.
- Compress recommendation: the compress icon next to a database lights up
  amber when fragmentation (free/total blocks) reaches 20 % in databases of
  at least 10 MB, with a tooltip hinting that compression is recommended; the
  icon turns grey again after a successful compact.
- SQL editor shortcut hint as a tooltip on the "SQL" label (Alt+Enter to run
  the query, Alt+Up/Alt+Down to browse the history).

### License
- Starting with version 1.4.0, WebDuck is licensed under the GNU Affero General
  Public License v3.0 (AGPLv3, "or any later version").

## [1.3.0] - 2026-08-01

### Added
- Parallel reads over the REST API: read-only connections to the same
  database now run concurrently (per-file reader-writer lock with writer
  preference).

### Changed
- REST API endpoints (`/db/*`, `/admin/*`) offload blocking engine calls to
  a threadpool via `asyncio.to_thread`, keeping the event loop free.
- Writes remain serialized (DuckDB single-writer model); the exclusive lock
  guarantees a read-only and a read-write connection never overlap.
