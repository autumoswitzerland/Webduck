# Migration Guide

This document describes what to watch out for when upgrading WebDuck between
versions. For a technical list of changes, see [CHANGELOG.md](CHANGELOG.md).

## 2.0.x -> 2.1.0

> **No mandatory action required for existing installations.** WebDuck 2.1.0 is
> backward compatible with existing 2.0.x data and configurations: existing
> projects and databases continue to work as before. The legacy external
> file/URL behavior is preserved for existing databases without an explicit
> setting.

WebDuck 2.1.0 introduces a per-database **External Access Lock** for DuckDB
file/URL access. The feature is security-relevant and changes defaults for new
or newly discovered databases.

### What changed

- **New databases:** Databases created by WebDuck default to
  `external_access=false` (locked). DuckDB external file/URL access is disabled
  for these databases until explicitly enabled.
- **Existing databases (legacy behavior preserved):** If a database existed
  before 2.1.0 and has no explicit `external_access` setting, WebDuck keeps the
  previous behavior on first 2.1.0 access by migrating it to
  `external_access=true`. The project is marked with
  `_external_access_migrated` in `data/<project>/.project.json`.
- **Newly discovered database files:** If a `.duckdb` file appears in a project
  directory after migration and has no explicit setting, WebDuck treats it as
  locked (`external_access=false`) until an admin enables it.
- **Explicit setting wins:** An explicit `databases.<db>.external_access` value
  is always respected.

### What to check before/after upgrading

1. **Identify databases that need file access.**  
   If your workflows use file/URL operations, enable external access for the
   affected database before running them:
   - SQL/file functions: `COPY ... TO/FROM`, `read_csv_auto()`,
     `read_parquet()`, `read_json_auto()`, `read_text()`, `ATTACH`
   - GUI file import/export
   - REST import/export endpoints

2. **Do not expect new databases to allow file access by default.**  
   After creating a new database, enable external access only if that database
   actually needs file/URL operations.

3. **Review REST clients that import/export by server path.**  
   REST import/export endpoints are affected by the External Access Lock. They
   are also subject to server-path validation (see below).

### GUI behavior when protection is active

When External Access Lock is active (amber in GUI, `external_access=false`):

- Normal SQL on tables inside the DuckDB file still works (`SELECT`, `INSERT`,
  `UPDATE`, `DELETE`, `CREATE TABLE`, ...).
- File-based GUI import/export is blocked.
- SQL editor/query execution and SQL upload are blocked when the SQL contains
  external file/URL functions.
- Management/maintenance functions remain available, including compaction,
  write protection toggle, external access toggle, and project/database
  management.

### REST API behavior when protection is active

When External Access Lock is active, affected calls return HTTP `403` with
`error_code="external_access_blocked"`:

- `POST /db/projects/{project}/databases/{db}/query`
- `POST /db/projects/{project}/databases/{db}/write`  
  when the executed SQL contains external file/URL functions.
- `POST /db/projects/{project}/databases/{db}/import/{table_name}?path=...&format=...`
- `GET /db/projects/{project}/databases/{db}/export/{table_name}?path=...&format=...`  
  for file-based CSV, Parquet, and JSON import/export.

Enable external access for the database before these file-based operations:

```http
PUT /admin/projects/{project}/databases/{db}/external-access
Content-Type: application/json

{"enabled": true}
```

### REST import/export server path restriction

WebDuck 2.1.0 validates caller-supplied REST import/export server paths against
`server.import_export_root`:

```yaml
server:
  import_export_root: ""   # empty = data_dir
```

- Default/empty: only paths inside `data_dir` are allowed.
- Set to an absolute path: only paths inside that directory are allowed.
- Paths outside the allowed root are rejected with HTTP `403`.

This applies to REST endpoints that take caller-supplied server paths. It does
not affect the normal Web UI upload/download flow, which uses managed temporary
files.

**Migration action:** If existing REST clients read/write import/export files
outside `data_dir`, configure `server.import_export_root` intentionally to the
required directory before upgrading those clients.

### Known edge cases / notes

- **Manual DB file drop into an empty project config edge case:** The legacy
  migration marker is stored in `.project.json`. If a project config is removed
  because it has no database entries, the marker can be lost. A `.duckdb` file
  manually added later may then be treated as a legacy existing DB on first
  access and migrated to `external_access=true`. Databases created through
  WebDuck are not affected because WebDuck sets `external_access=false`
  explicitly.
- **First-access migration writes config:** For legacy projects without an
  explicit setting, the first 2.1.0 access may write/update `.project.json`.
  This is expected.
- **Error detection:** WebDuck maps DuckDB external-access errors to a clear
  `external_access_blocked` response. If DuckDB changes error wording in future
  versions, detection may need adjustment.
