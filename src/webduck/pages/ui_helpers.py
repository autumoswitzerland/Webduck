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

"""Shared UI components — header, drawer, footer, dark theme.

Every authenticated page calls apply_dark_theme(), make_header(),
make_drawer(), and make_footer() to get a consistent look and feel.
"""

from nicegui import app as nicegui_app
from nicegui import ui

from webduck.pages import context as ctx

# Per-client storage key for the left drawer.  The drawer is created after the
# header, so the menu button looks it up on click instead of capturing it.  A
# module-level global would point at whichever client loaded a page last and
# toggle that browser tab's drawer instead of the clicking one.
_DRAWER_STORAGE_KEY = "wd_drawer"


def _toggle_drawer() -> None:
    """Toggle the left drawer belonging to the client that triggered the click."""
    drawer = nicegui_app.storage.client.get(_DRAWER_STORAGE_KEY)
    if drawer is not None:
        drawer.toggle()


def apply_dark_theme():
    """Enable Quasar dark mode and apply the active UI theme.

    The global dark-theme CSS is loaded once at application startup from
    src/webduck/static/webduck.css via ui.add_css(..., shared=True).
    The selected color theme (violet/gray) is stored in user storage.
    """
    ui.dark_mode(True)
    theme = nicegui_app.storage.user.get("theme", "violet")
    if theme not in ("violet", "gray"):
        theme = "violet"
    ui.run_javascript(
        f"localStorage.setItem('webduck-theme','{theme}');"
        f"document.documentElement.setAttribute('data-theme','{theme}');"
    )


def do_logout():
    """Clear user session and redirect to the login page.

    Preserves the explicit language and theme preferences, but clears all
    other user-storage data (auth token, username, flash, etc.) to avoid
    keeping an authenticated session cache.
    """
    language = nicegui_app.storage.user.get("language")
    theme = nicegui_app.storage.user.get("theme")
    nicegui_app.storage.user.clear()
    if language:
        nicegui_app.storage.user["language"] = language
    if theme in ("violet", "gray"):
        nicegui_app.storage.user["theme"] = theme
    ui.navigate.to("/login")


def require_user() -> bool:
    """Enforce a valid, still-existing session user; redirect to login otherwise.

    Returns ``True`` when the session holds a token for a username that still
    exists in the auth manager.  Otherwise the session is cleared and the
    browser is redirected to the login page — a deleted user must not be able
    to keep using the GUI (e.g. execute queries or write history from an
    already-open page).
    """
    user = nicegui_app.storage.user
    username = user.get("username", "")
    if (
        not user.get("token")
        or not username
        or ctx.auth is None
        or not ctx.auth.user_exists(username)
    ):
        do_logout()
        return False
    return True


def make_header(_, page_title: str = ""):
    """Build the shared top header bar.

    Left side  — project icon (if configured) + version string + page title.
    Right side — hamburger button that toggles the navigation drawer.
    """
    title_text = f"WebDuck {ctx.version}"
    if page_title:
        title_text += f" — {page_title}"

    with ui.header().classes("wd-header-bar items-center"):
        # -- Title row: optional icon + "WebDuck vX.Y.Z — Page Title"
        with ui.row().classes("items-center gap-2"):
            if ctx.icon:
                ui.html(
                    f'<img src="/static/{ctx.icon}" alt="icon" class="wd-header-logo">'
                )
            ui.label(title_text).classes("text-h5 text-bold wd-header-title")
        ui.space()
        # -- Language selector + menu toggle button (right-aligned)
        with ui.row().classes("items-center gap-2"):
            from webduck.i18n import get_language_name, get_supported_languages

            with ui.row().classes("items-center gap-0"):
                with ui.button().props("flat round").classes("wd-lang-btn"):
                    ui.icon("language").classes("wd-text-muted-icon")
                    with ui.menu().props('anchor="bottom right" self="top right"').classes(
                        "wd-lang-menu"
                    ):
                        for code in get_supported_languages():
                            lang_code = code

                            def _set_lang(c=lang_code):
                                nicegui_app.storage.user["language"] = c
                                ui.navigate.reload()

                            ui.menu_item(get_language_name(code), on_click=_set_lang).classes(
                                "wd-lang-menu-item"
                            )

                def _toggle_theme():
                    current = nicegui_app.storage.user.get("theme", "violet")
                    new_theme = "gray" if current == "violet" else "violet"
                    nicegui_app.storage.user["theme"] = new_theme
                    ui.run_javascript(
                        f"localStorage.setItem('webduck-theme','{new_theme}');"
                        f"document.documentElement.setAttribute('data-theme','{new_theme}');"
                    )

                with ui.button(on_click=_toggle_theme).props("flat round").classes("wd-lang-btn").tooltip(
                    _("theme")
                ):
                    ui.icon("palette").classes("wd-text-muted-icon")

                with ui.button(on_click=_toggle_drawer).props("flat round").classes("wd-lang-btn"):
                    ui.icon("menu").classes("wd-text-muted-icon")


def make_drawer(_):
    """Build the shared left navigation drawer.

    Contains navigation links (Dashboard, Projects, Browse, SQL Editor,
    Import/Export), external links (API docs, documentation), and a
    logout button.  The drawer is stored in the volatile per-client
    storage so the header menu button toggles this client's drawer
    (see ``_toggle_drawer``).
    """
    with ui.left_drawer().classes("wd-drawer-bar").props("bordered width=200") as drawer:

        """
        ui.item_label(_("navigation")).classes(
            "text-h6 text-bold q-mb-xs"
        ).classes("wd-text-yellow")
        """

        # -- Navigation links: each item navigates to its target route.
        for label, target, icon in [
            (_("dashboard"), "/", "dashboard"),
            (_("projects"), "/projects", "folder_open"),
            (_("browse"), "/browse", "account_tree"),
            (_("sql_editor"), "/query", "code"),
            (_("import_export"), "/import", "upload_file"),
            (_("trash"), "/trash", "delete_sweep"),
        ]:
            with ui.item(
                on_click=lambda t=target: ui.navigate.to(t)
            ).classes("wd-drawer-nav-item").props("clickable"):
                with ui.item_section().props("side"):
                    ui.icon(icon).classes("wd-drawer-nav-icon")
                ui.item_section(label)

        # -- External link: opens the Swagger/OpenAPI docs in a new tab.
        # Rendered as a real anchor (tag=a) so Safari's popup blocker does
        # not reject the new tab (window.open after a websocket round-trip
        # is not considered a direct user gesture).
        with ui.item().classes(
            "wd-drawer-ext-link"
        ).props("clickable tag=a href=/docs target=_blank"):
            with ui.item_section().props("side"):
                ui.icon("api").classes("wd-drawer-ext-icon")
            ui.item_section("API")

        # -- External link: opens the project documentation in a new tab.
        with ui.item().classes(
            "wd-drawer-ext-link"
        ).props(f"clickable tag=a href={ctx.DOCS_URL} target=_blank"):
            with ui.item_section().props("side"):
                ui.icon("menu_book").classes("wd-drawer-ext-icon")
            ui.item_section("Docs")

        # -- Logout: clears session and redirects to /login.
        with ui.item(
            on_click=do_logout
        ).classes("wd-drawer-logout").props("clickable"):
            with ui.item_section().props("side"):
                ui.icon("logout").classes("wd-drawer-logout-icon")
            ui.item_section(_("logout"))

    nicegui_app.storage.client[_DRAWER_STORAGE_KEY] = drawer


def make_footer(_):
    """Build the shared bottom footer bar.

    Displays copyright notice, quick links (API, Docs, GitHub, Donate),
    and the currently logged-in username.  All links open in new tabs.
    """
    from webduck.pages.context import AUTUMO_URL, DONATE_URL
    with ui.footer().classes("bg-[#040d12] items-center wd-footer"):
        with ui.row().classes("items-center gap-4 w-full justify-center"):

            # -- Copyright block: autumo logo + "© 2026 autumo GmbH — Licensed under AGPLv3"
            with ui.row().classes("items-center gap-1"):
                ui.html(
                    '<img src="/static/footer-logo.png" class="wd-footer-logo">'
                )
                ui.html(
                    f'<span class="wd-footer-text">'
                    f'&copy; 2026 <a href="{AUTUMO_URL}" target="_blank" class="wd-footer-link">autumo GmbH</a>'
                    f' &mdash; Licensed under AGPLv3'
                    f'</span>'
                )

            ui.label("|").classes("wd-footer-separator")

            # -- Landing page. Real anchors avoid Safari's popup blocker
            # (window.open after a websocket round-trip is not a gesture).
            ui.link("Website", "https://webduck.autumo.ch/", new_tab=True).classes("wd-footer-link")

            ui.label("|").classes("wd-footer-separator")

            # -- GitHub link: opens the source repository.
            ui.link(
                "GitHub",
                "https://github.com/autumoswitzerland/Webduck",
                new_tab=True,
            ).classes("wd-footer-link")

            ui.label("|").classes("wd-footer-separator")

            # -- Donate link: opens the PayPal donation page.
            ui.link("Donate", DONATE_URL, new_tab=True).classes("wd-footer-link")

            ui.label("|").classes("wd-footer-separator")

            # -- Logged-in username display (read from NiceGUI user storage).
            username = nicegui_app.storage.user.get("username", "")
            with ui.row().classes("items-center gap-1"):
                ui.label(f"{_('username')}:").classes("wd-text-footer-meta")
                ui.label(username).classes("wd-text-username")
