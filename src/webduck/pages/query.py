# ------------------------------------------------------------------------------
# Copyright (c) 2026 autumo GmbH. All rights reserved.
#
# Licensed under the GNU Affero General Public License v3.0 (AGPLv3).
# See LICENSE file in the project root for full license information.
#
# This file is part of WebDuck. WebDuck is free software: you can redistribute
# it and/or modify it under the terms of the GNU Affero General Public License
# as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
# ------------------------------------------------------------------------------

"""SQL Queries + Upload page.

Provides two modes of SQL execution:
1. **Interactive editor** — type or paste multi-statement SQL, execute
   against the selected database, and see results rendered as tables or
   status messages.
2. **File upload** — drag-and-drop or click-to-upload a ``.sql`` file,
   which is read client-side and sent to the server for sequential
   multi-statement execution.
"""

import asyncio
import re

from nicegui import events, ui

from webduck.pages import context as ctx
from webduck.pages.context import (
    BG_CARD,
    TEXT_DIM,
    TEXT_SOFT,
    YELLOW,
    YELLOW_LIGHT,
)
from webduck.pages.ui_helpers import (
    apply_dark_theme,
    make_drawer,
    make_footer,
    make_header,
    require_user,
)
from webduck.pages.user_prefs import (
    add_query_history,
    get_query_history,
    get_user_pref,
    remove_query_history_entry,
    set_user_pref,
)


def register():
    """Register the ``/query`` page route with NiceGUI."""
    from webduck.i18n import get_user_translator

    @ui.page("/query")
    def query_page():
        _ = get_user_translator()
        apply_dark_theme()
        ui.page_title(f"WebDuck {ctx.version} — SQL Queries")

        # Auth guard: redirect to login if the session is invalid or the
        # user account no longer exists (e.g. deleted while logged in).
        if not require_user():
            return

        make_header(_)
        make_drawer(_)
        make_footer(_)

        # Prevent the browser from opening dropped files as URLs — required
        # even when the drop zone is disabled (write-protected), otherwise a
        # drop would open the file in a new browser tab.
        ui.run_javascript("""
            document.addEventListener('dragover', function(e) { e.preventDefault(); });
            document.addEventListener('drop', function(e) { e.preventDefault(); });
        """)

        # ── Card 1: Project & DB Selection (shared) ────────────
        # Both the interactive editor and file upload use these dropdowns.
        # Selections are persisted per-user via the user_prefs system.
        with ui.card().classes("w-full"):
            ui.label(_("select_database")).classes(
                "text-h5"
            ).style(f"color: {YELLOW_LIGHT}")

            with ui.row().classes("w-full gap-4"):
                projects = ctx.storage.list_projects()
                # Restore the user's last-used project if it still exists.
                saved_proj = get_user_pref("query", "project")
                default_proj = (
                    saved_proj if saved_proj in projects
                    else (projects[0] if projects else None)
                )
                project_select = ui.select(
                    projects,
                    label=_("projects"),
                    value=default_proj,
                ).classes("w-40")

                database_select = ui.select(
                    [], label=_("databases")
                ).classes("w-40")

            if not projects:
                ui.label(_("no_projects_found")).classes(
                    "text-caption q-mt-sm"
                ).style(f"color: {TEXT_DIM}")

            def update_databases():
                """Refresh the database dropdown when the project changes.

                Restores the previously selected database if it still
                exists in the new project, otherwise selects the first one.
                """
                if project_select.value:
                    databases = ctx.storage.list_databases(
                        project_select.value
                    )
                    saved_db = get_user_pref("query", "database")
                    target = (
                        saved_db if saved_db in databases
                        else (databases[0] if databases else None)
                    )
                    database_select.set_options(
                        databases, value=target
                    )
                    set_user_pref(
                        "query", "project", project_select.value
                    )
                    if target:
                        set_user_pref("query", "database", target)
                    # Refresh history even if the database name is
                    # unchanged (same name in a different project),
                    # since on_value_change does not fire then.
                    if history_ready[0]:
                        render_history()
                else:
                    database_select.set_options([], value=None)

            project_select.on_value_change(update_databases)

            # Refresh the history panel when the database changes.
            # Guarded by ``history_ready`` because the dropdown can fire
            # during the initial page build before the panel exists.
            history_ready = [False]

            # Holds a callback (set by Card 3) that shows/hides the
            # write-protection hint in the SQL upload drop zone.
            _wp_hint_ref = [None]

            def on_database_change():
                if database_select.value:
                    set_user_pref(
                        "query", "database", database_select.value
                    )
                if history_ready[0]:
                    render_history()
                if _wp_hint_ref[0]:
                    _wp_hint_ref[0]()

            database_select.on_value_change(on_database_change)
            update_databases()

        # ── Card 2: SQL Queries ────────────────────────────────
        with ui.card().classes("w-full q-mt-sm"):
            with ui.row().classes("items-center gap-2"):
                ui.label(_("sql_queries")).classes(
                    "text-h5"
                ).style(f"color: {YELLOW_LIGHT}")
                ui.label(_("sql_editor_hint")).classes(
                    "text-caption"
                ).style("color: #888; font-size: 0.9em;")

                with ui.dialog() as shortcuts_dialog, ui.card().style(
                    "background: #1E1E1E; border: 1px solid #333; min-width: 320px;"
                ):
                    ui.label(_("keyboard_shortcuts")).classes(
                        "text-h6"
                    ).style(f"color: {YELLOW}")
                    for keys, desc in [
                        ("Alt+Enter", _("execute_query")),
                        ("Alt+Up", _("shortcut_history_previous")),
                        ("Alt+Down", _("shortcut_history_next")),
                    ]:
                        with ui.row().classes("w-full items-center gap-3 q-py-xs"):
                            ui.label(keys).style(
                                "color: #FFD54F; font-family: monospace; min-width: 90px;"
                            )
                            ui.label(desc).style(f"color: {TEXT_SOFT}")
                    ui.button(_("close"), on_click=shortcuts_dialog.close).props(
                        "outline color=grey"
                    ).classes("q-mt-sm border-button")

                with ui.button(
                    on_click=shortcuts_dialog.open,
                ).props("flat round dense").tooltip(_("keyboard_shortcuts")):
                    ui.icon("keyboard").style("color: #888888 !important;")

            ui.label("SQL").classes(
                "text-caption text-bold q-mb-xs"
            )
            sql_input = ui.textarea(
                placeholder="SELECT * FROM table_name",
            ).classes("w-full")

            # ── Query history panel ────────────────────────────
            # Expandable list of the user's last successful queries for
            # the selected database, directly below the editor.  Clicking
            # an entry loads it into the editor.  Ctrl+Up / Ctrl+Down
            # cycle through the history in shell style (see below).
            history_expansion = ui.expansion(
                _("query_history"), icon="history"
            ).classes("w-full q-mt-sm q-query-history").style(
                "border-radius: 8px; overflow: hidden;"
            )
            ui.add_css(
                ".q-query-history .q-item__section--avatar .q-icon "
                "{ color: #888888 !important; }"
                ".q-query-history .q-expansion-item__content {"
                " border-radius: 0 0 8px 8px;"
                " padding-left: 8px; padding-right: 8px;"
                "}"
            )

            with history_expansion:
                history_list = ui.column().classes("w-full gap-1")

            history_state = {"idx": None, "orig": ""}

            def reset_history_state():
                history_state["idx"] = None
                history_state["orig"] = ""

            def set_editor_sql(sql: str) -> None:
                sql_input.value = sql
                reset_history_state()
                history_expansion.set_value(False)

            def render_history(collapse: bool = True) -> None:
                """Render the saved queries for the current database."""
                # Collapse first: NiceGUI/Quasar re-opens a closed expansion
                # whenever its content is rebuilt (clear + re-add), so without
                # this the panel would pop open after every executed query.
                # Deleting an entry keeps the panel open (collapse=False).
                if collapse:
                    history_expansion.set_value(False)
                project = project_select.value
                db = database_select.value
                history_list.clear()
                if not project or not db:
                    return
                entries = get_query_history(project, db)
                if not entries:
                    with history_list:
                        ui.label(_("no_history")).style(
                            f"color: {TEXT_DIM}; font-size: 0.85em;"
                        )
                    return
                with history_list:
                    for sql in entries:
                        display = (
                            sql if len(sql) <= 80 else sql[:80] + "…"
                        )
                        with ui.row().classes(
                            "w-full items-center no-wrap gap-1"
                        ):
                            ui.label(display).classes(
                                "query-history-entry"
                            ).style(
                                "flex: 1 1 auto; min-width: 0;"
                            ).tooltip(sql).on(
                                "click", lambda s=sql: set_editor_sql(s)
                            )
                            ui.button(
                                icon="close",
                                on_click=lambda s=sql: delete_history_entry(s),
                            ).props(
                                "flat round dense size=sm"
                            ).tooltip(_("delete")).style("color: #888888;")

            def delete_history_entry(sql: str) -> None:
                """Remove a single query from the current history list."""
                remove_query_history_entry(
                    project_select.value,
                    database_select.value,
                    sql,
                )
                reset_history_state()
                render_history(collapse=False)

            def cycle_history(direction: int) -> None:
                """Shell-style history navigation (-1 = newer, +1 = older).

                ``idx`` is ``None`` while the editor holds fresh input; the
                first Ctrl+Up stores the current text as the "free line".
                """
                db = database_select.value
                if not db:
                    return
                project = project_select.value
                entries = get_query_history(project, db)
                if not entries:
                    return
                if history_state["idx"] is None:
                    history_state["idx"] = len(entries)
                    history_state["orig"] = sql_input.value
                idx = history_state["idx"]
                if direction < 0:
                    if idx > 0:
                        idx -= 1
                    if idx < len(entries):
                        sql_input.value = entries[idx]
                else:
                    if idx is None:
                        return
                    idx += 1
                    if idx >= len(entries):
                        idx = None
                        sql_input.value = history_state["orig"]
                    else:
                        sql_input.value = entries[idx]
                history_state["idx"] = idx

            async def on_editor_keydown(e: events.GenericEventArguments):
                """Handle key events inside the SQL editor."""
                args = e.args if isinstance(e.args, dict) else {}

                # Alt+Enter
                if args.get("altKey") and args.get("key") == "Enter":
                    await execute_query()
                    return

                # Alt+Up / Alt+Down
                if not args.get("altKey"):
                    return
                key = args.get("key")
                if key == "ArrowUp":
                    cycle_history(-1)
                elif key == "ArrowDown":
                    cycle_history(1)

            sql_input.on("keydown", on_editor_keydown)
            sql_input.on("input", lambda e: reset_history_state())

            # Prevent the browser default (caret jumps to line start/end)
            # for Alt+Arrow keys; NiceGUI's keydown handler does the rest.
            ui.run_javascript(f"""
                (function() {{
                    var el = document.getElementById('{sql_input.id}');
                    if (!el) return;
                    var ta = el.querySelector('textarea');
                    if (!ta) return;
                    ta.addEventListener('keydown', function(e) {{
                        if (e.altKey &&
                            (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {{
                            e.preventDefault();
                        }}
                    }});
                }})();
            """)

            history_ready[0] = True
            render_history()

            result_area = ui.card().classes("w-full mt-4 shadow-none")

            def _result_message(result, sql_text):
                """Classify a query result into display categories.

                Returns a (kind, data) tuple where kind is:
                  - "table"  → result has columns/rows, render as a Quasar table
                  - "text"   → DML/DDL status message (e.g. "3 rows inserted")
                  - None     → error message in data
                """
                if not result["success"]:
                    return None, result["error"]
                sql_upper = sql_text.strip().upper()
                # DDL/DML statements that don't return rows.
                is_ddl_dml = sql_upper.split()[0] in (
                    "CREATE", "DROP", "ALTER", "INSERT",
                    "UPDATE", "DELETE", "TRUNCATE",
                )
                if result["columns"] and not is_ddl_dml:
                    return "table", result
                rc = result.get("row_count", 0)
                if sql_upper.startswith("INSERT"):
                    key = "row_inserted" if rc == 1 else "rows_inserted"
                    return "text", _(key) % rc
                elif sql_upper.startswith("UPDATE"):
                    key = "row_updated" if rc == 1 else "rows_updated"
                    return "text", _(key) % rc
                elif sql_upper.startswith("DELETE"):
                    key = "row_deleted" if rc == 1 else "rows_deleted"
                    return "text", _(key) % rc
                elif sql_upper.startswith("CREATE TABLE"):
                    # Extract the table name from the CREATE TABLE statement.
                    m = re.search(
                        r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?'
                        r'[`"\']?(\w+)',
                        sql_text, re.IGNORECASE,
                    )
                    tbl = m.group(1) if m else "?"
                    return "text", f"Table '{tbl}' created"
                elif sql_upper.startswith("DROP TABLE"):
                    m = re.search(
                        r'DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?'
                        r'[`"\']?(\w+)',
                        sql_text, re.IGNORECASE,
                    )
                    tbl = m.group(1) if m else "?"
                    return "text", f"Table '{tbl}' dropped"
                else:
                    return "text", _("query_executed")

            async def execute_query():
                """Execute the SQL textarea contents against the selected database.

                Multi-statement SQL is split by the storage engine and
                executed sequentially.  Each statement's result is rendered
                as either a table or a status message.  On full success
                the input is cleared.
                """
                # A deleted user must not execute anything — even on a page
                # that was already open before the account was removed.
                if not require_user():
                    return
                if not sql_input.value or not database_select.value:
                    return

                # Write-protected databases only allow reads.  If the entered
                # SQL contains a write statement (DDL/DML), show a clear,
                # persistent popup — the execution still runs so the technical
                # DuckDB error appears in the result area below.
                from webduck.auth.manager import ProjectAuth
                _pa = ctx.project_auth or ProjectAuth(ctx.storage.data_dir)
                if _pa.is_database_write_protected(
                    project_select.value, database_select.value
                ):
                    _write_kw = ("CREATE", "DROP", "ALTER", "INSERT",
                                 "UPDATE", "DELETE", "TRUNCATE")
                    _first_kw = sql_input.value.strip().upper().split()[0] if sql_input.value.strip() else ""
                    if _first_kw in _write_kw:
                        ui.notification(
                            _("write_protection_hint"),
                            type="negative",
                            timeout=None,
                            close_button=True,
                        )

                try:
                    results = ctx.storage.execute_queries(
                        project_select.value,
                        database_select.value,
                        sql_input.value,
                    )
                except Exception as e:
                    from webduck.logging import log_error
                    log_error(
                        f"SQL query error "
                        f"[{project_select.value}"
                        f"/{database_select.value}]: {e}"
                    )
                    results = [
                        {
                            "success": False,
                            "error": str(e),
                            "sql": sql_input.value,
                        }
                    ]

                # Render results: tables get a Quasar table, DML gets a
                # status line, errors are shown in red.
                with result_area:
                    result_area.clear()
                    all_ok = True
                    for result in results:
                        kind, data = _result_message(
                            result, result.get("sql", "")
                        )
                        if kind == "table":
                            rc = data["row_count"]
                            if rc == 0:
                                ui.label(_("no_rows_found")).classes(
                                    "text-caption q-mt-sm"
                                ).style(f"color: {TEXT_DIM}")
                            else:
                                ui.table(
                                    columns=[
                                        {"name": c, "label": c, "field": c}
                                        for c in data["columns"]
                                    ],
                                    rows=[
                                        {
                                            c: v
                                            for c, v in zip(
                                                data["columns"], row
                                            )
                                        }
                                        for row in data["rows"]
                                    ],
                                ).classes("w-full").props(
                                    "flat bordered"
                                )
                                key = (
                                    "row_returned"
                                    if rc == 1
                                    else "rows_returned"
                                )
                                ui.label(_(key) % rc).classes(
                                    "text-caption q-mt-sm"
                                )
                        elif kind == "text":
                            ui.label(data).style(
                                f"color: {TEXT_DIM}"
                            )
                        else:
                            if result.get("error_code") == "external_access_blocked":
                                ui.notification(
                                    _("external_access_hint"),
                                    type="negative",
                                    timeout=None,
                                    close_button=True,
                                )
                                ui.label(_("external_access_hint")).style("color: #f64337")
                            else:
                                ui.label(data).style("color: #f64337")
                            all_ok = False
                    # Save the query to the per-user history and clear the
                    # editor only if every statement succeeded.
                    if all_ok:
                        add_query_history(
                            project_select.value,
                            database_select.value,
                            sql_input.value,
                        )
                        render_history()
                        sql_input.value = ""

            ui.button(
                _("execute_query"), on_click=execute_query
            ).props("outline color=amber").classes(
                "mt-2 border-button"
            )

        # ── Card 3: SQL Upload ─────────────────────────────────
        # Drag-and-drop zone for .sql files.  The file is read entirely
        # client-side via FileReader and stored in a JS global; the
        # server never receives the raw file — only the text content.
        with ui.card().classes("w-full q-mt-sm"):
            ui.label(_("sql_upload")).classes(
                "text-h5"
            ).style(f"color: {YELLOW_LIGHT}")

            dsf = _("drop_sql_file")
            wp_text = _("write_protection_hint")
            # HTML drop zone: dashed border, hidden file input, info div.
            # The main text lives in its own element so the write-protection
            # hint can replace it inside the zone when a protected database
            # is selected (same approach as the import widget label).
            drop_html = f"""
            <div id="sql-drop-zone" style="
                border: 2px dashed #444;
                border-radius: 8px;
                padding: 32px;
                text-align: center;
                color: #888;
                cursor: pointer;
                margin-bottom: 12px;
            ">
                <div id="sql-drop-text">{dsf}</div>
                <input type="file" id="sql-file-input"
                    accept=".sql" style="display:none;">
                <div id="sql-file-info"
                    style="margin-top: 8px; font-size: 0.9em;">
                </div>
            </div>
            """
            ui.html(drop_html)

            def _update_wp_hint():
                """Show/hide the write-protection state in the drop zone.

                For write-protected databases the drop zone itself is
                disabled (no clicks, no drops, dimmed look) and its main
                text is replaced by the write-protection hint.  The execute
                button stays enabled — it is a no-op without a file anyway.
                """
                from webduck.auth.manager import ProjectAuth
                _pa = ctx.project_auth or ProjectAuth(ctx.storage.data_dir)
                _protected = bool(
                    database_select.value
                ) and _pa.is_database_write_protected(
                    project_select.value, database_select.value
                )
                _zone_css = (
                    "pointerEvents='none'; opacity='0.4'; "
                    "borderColor='#666'; cursor='default';"
                    if _protected
                    else "pointerEvents='auto'; opacity='1'; "
                         "borderColor='#444'; cursor='pointer';"
                )
                ui.run_javascript(
                    f"""
                    var zone = document.getElementById('sql-drop-zone');
                    if (zone) {{
                        zone.style.{_zone_css}
                        var text = document.getElementById('sql-drop-text');
                        if (text) {{
                            text.textContent =
                                '{wp_text if _protected else dsf}';
                        }}
                    }}
                    """
                )

            _wp_hint_ref[0] = _update_wp_hint
            _update_wp_hint()

            # Client-side JS: click opens file picker, drag highlights the
            # zone, drop reads the file as text and stores it for the server.
            js_setup = f"""
            setTimeout(function() {{
                var zone = document.getElementById('sql-drop-zone');
                var fileInput = document.getElementById('sql-file-input');
                if (!zone || !fileInput) return;

                // Click anywhere in the zone to open the file picker.
                zone.addEventListener('click', function() {{
                    fileInput.click();
                }});

                // Visual feedback during drag-over.
                zone.addEventListener('dragover', function(e) {{
                    e.preventDefault();
                    zone.style.borderColor = '{YELLOW}';
                    zone.style.background = '#1a1a1a';
                }});

                zone.addEventListener('dragleave', function() {{
                    zone.style.borderColor = '#444';
                    zone.style.background = 'transparent';
                }});

                // On drop: read the file as text and store in a JS global.
                zone.addEventListener('drop', function(e) {{
                    e.preventDefault();
                    zone.style.borderColor = '#444';
                    zone.style.background = 'transparent';
                    var file = e.dataTransfer.files[0];
                    if (file && file.name.toLowerCase().endsWith('.sql')) {{
                        readFile(file);
                    }} else if (file) {{
                        alert('{_("only_sql_allowed")}');
                    }}
                }});

                // Also handle click-to-upload via the hidden file input.
                fileInput.addEventListener('change', function(e) {{
                    var file = e.target.files[0];
                    if (file && file.name.toLowerCase().endsWith('.sql')) {{
                        readFile(file);
                    }} else if (file) {{
                        alert('{_("only_sql_allowed")}');
                        fileInput.value = '';
                    }}
                }});

                function readFile(file) {{
                    // Enforce the server-configured max upload size.
                    if (file.size > {ctx.max_upload_mb * 1024 * 1024}) {{
                        alert('{_("file_too_large").format(ctx.max_upload_mb)}');
                        return;
                    }}
                    var reader = new FileReader();
                    reader.onload = function(e) {{
                        // Store the SQL text in a global so the Python side can retrieve it.
                        window._sqlUploadContent = e.target.result;
                        var info = document.getElementById('sql-file-info');
                        if (info) {{
                            var sizeKB = (file.size / 1024).toFixed(1);
                            var msg = '{_("file_loaded")}'.replace(
                                '%s', file.name + ' (' + sizeKB + ' KB)'
                            );
                            info.textContent = msg;
                            info.style.color = '{TEXT_SOFT}';
                        }}
                    }};
                    reader.readAsText(file);
                }}
            }}, 100);
            """
            ui.run_javascript(js_setup)

            upload_result_area = ui.card().classes(
                "w-full mt-4 shadow-none"
            )

            async def execute_upload():
                """Execute the uploaded SQL file contents.

                Retrieves the text from the JS global ``_sqlUploadContent``,
                shows a                 spinner dialog while queries run in a background
                thread, then displays a success/error summary.  On full
                success the upload state is reset (file info cleared,
                drop zone border reset).
                """
                # A deleted user must not execute anything — even on a page
                # that was already open before the account was removed.
                if not require_user():
                    return
                if not database_select.value:
                    return

                # Retrieve the SQL text that the client-side JS stored.
                js_result = await ui.run_javascript(
                    'window._sqlUploadContent || ""',
                    timeout=3,
                )
                sql_text = js_result
                if not sql_text:
                    return

                # Write-protected databases only allow reads.  If the
                # uploaded SQL contains a write statement (DDL/DML), show a
                # clear, persistent popup — the execution still runs so the
                # technical DuckDB error appears in the result area below.
                from webduck.auth.manager import ProjectAuth
                _pa = ctx.project_auth or ProjectAuth(ctx.storage.data_dir)
                if _pa.is_database_write_protected(
                    project_select.value, database_select.value
                ):
                    _write_kw = ("CREATE", "DROP", "ALTER", "INSERT",
                                 "UPDATE", "DELETE", "TRUNCATE")
                    _first_kw = sql_text.strip().upper().split()[0] if sql_text.strip() else ""
                    if _first_kw in _write_kw:
                        ui.notification(
                            _("write_protection_hint"),
                            type="negative",
                            timeout=None,
                            close_button=True,
                        )

                # Show a modal spinner while the queries execute.
                with ui.dialog() as progress_dialog, ui.card().classes(
                    "items-center gap-4"
                ).style(
                    f"background: {BG_CARD}; "
                    "border-radius: 12px; "
                    "padding: 32px 48px;"
                ):
                    ui.spinner(size="xl", color="amber")
                    ui.label(_("sql_upload")).style(
                        f"color: {TEXT_SOFT}; font-size: 1.1em;"
                    )
                progress_dialog.open()

                # Run queries in a thread so the UI stays responsive.
                results = await asyncio.to_thread(
                    ctx.storage.execute_queries,
                    project_select.value,
                    database_select.value,
                    sql_text,
                )

                progress_dialog.close()

                # Display per-statement results: green for success, red for errors.
                with upload_result_area:
                    upload_result_area.clear()
                    error_count = 0
                    success_count = 0
                    for result in results:
                        if result["success"]:
                            success_count += 1
                        else:
                            error_count += 1
                            if result.get("error_code") == "external_access_blocked":
                                ui.notification(
                                    _("external_access_hint"),
                                    type="negative",
                                    timeout=None,
                                    close_button=True,
                                )
                                ui.label(_("external_access_hint")).style("color: #f64337")
                            else:
                                ui.label(result["error"]).style("color: #f64337")

                    if error_count == 0 and success_count > 0:
                        key = (
                            "statement_executed"
                            if success_count == 1
                            else "statements_executed"
                        )
                        ui.label(_(key) % success_count).style(
                            "color: #66BB6A"
                        )
                        # Reset the upload zone on full success.
                        await ui.run_javascript(
                            """
                            window._sqlUploadContent = "";
                            var info = document.getElementById('sql-file-info');
                            if (info) { info.textContent = ''; }
                            var zone = document.getElementById('sql-drop-zone');
                            if (zone) { zone.style.borderColor = '#444'; }
                            """,
                            timeout=3,
                        )
                    elif error_count == 0 and success_count == 0:
                        ui.label(_("no_file_loaded")).style(
                            f"color: {TEXT_DIM}"
                        )

            ui.button(
                _("execute_upload"), on_click=execute_upload
            ).props("outline color=amber").classes(
                "mt-2 border-button"
            )
