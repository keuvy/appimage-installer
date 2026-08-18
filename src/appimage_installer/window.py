from __future__ import annotations

from pathlib import Path

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from appimage_installer import APP_ID, APP_NAME, __version__
from appimage_installer.async_jobs import run_async
from appimage_installer.core.elf import AppImageError
from appimage_installer.core.extract import InspectedAppImage, inspect_appimage
from appimage_installer.core.install import (
    InstallRequest,
    InstalledApp,
    find_installed,
    install_app,
    list_installed,
    uninstall_app,
    update_installed,
)
from appimage_installer.core.sandbox import SandboxOptions
from appimage_installer.core.updates import check_for_update, download_file
from appimage_installer.install_dialog import InstallDialog
from appimage_installer.host import spawn_host
from appimage_installer.paths import applications_dir
from appimage_installer.widgets import icon_image


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_title(APP_NAME)
        self.set_default_size(980, 640)
        self._apps: list[InstalledApp] = []
        self._selected: InstalledApp | None = None
        self._loading_details = False
        self._busy = False

        self._toast = Adw.ToastOverlay()
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        open_btn = Gtk.Button(label="Open AppImage")
        open_btn.add_css_class("suggested-action")
        open_btn.connect("clicked", self._open_file)
        header.pack_start(open_btn)

        menu_btn = Gtk.MenuButton()
        menu_btn.set_icon_name("open-menu-symbolic")
        menu_btn.set_menu_model(self._build_menu())
        header.pack_end(menu_btn)
        toolbar.add_top_bar(header)

        split = Adw.NavigationSplitView()
        split.set_sidebar(Adw.NavigationPage.new(self._build_sidebar(), "Installed"))
        split.set_content(Adw.NavigationPage.new(self._build_details(), "Details"))
        toolbar.set_content(split)
        self._toast.set_child(toolbar)
        self.set_content(self._toast)

        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self._on_drop)
        self.add_controller(drop)

        self._install_actions()
        self.reload()

    def _build_menu(self) -> Gio.Menu:
        menu = Gio.Menu()
        menu.append("Check all updates", "win.check-updates")
        menu.append("Open Applications folder", "win.open-folder")
        menu.append("About", "win.about")
        return menu

    def _install_actions(self) -> None:
        for name, callback in (
            ("check-updates", self._check_all_updates),
            ("open-folder", self._open_apps_folder),
            ("about", self._about),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)

    def _build_sidebar(self) -> Gtk.Widget:
        toolbar = Adw.ToolbarView()
        bar = Adw.HeaderBar()
        bar.set_show_end_title_buttons(False)
        toolbar.add_top_bar(bar)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_start(8)
        box.set_margin_end(8)
        box.set_margin_bottom(8)

        self._search = Gtk.SearchEntry()
        self._search.set_placeholder_text("Search apps")
        self._search.connect("search-changed", lambda *_: self._fill_list())
        box.append(self._search)

        self._category = Gtk.DropDown.new_from_strings(["All categories"])
        self._category.connect("notify::selected", lambda *_: self._fill_list())
        box.append(self._category)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._list = Gtk.ListBox()
        self._list.add_css_class("navigation-sidebar")
        self._list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._list.connect("row-selected", self._on_row_selected)
        scrolled.set_child(self._list)
        box.append(scrolled)

        self._empty_sidebar = Adw.StatusPage(
            icon_name="application-x-executable-symbolic",
            title="No AppImages yet",
            description="Open an AppImage or drop one here to install it as a desktop app.",
        )
        self._empty_sidebar.set_vexpand(True)

        self._sidebar_stack = Gtk.Stack()
        self._sidebar_stack.add_named(box, "list")
        self._sidebar_stack.add_named(self._empty_sidebar, "empty")
        toolbar.set_content(self._sidebar_stack)
        return toolbar

    def _build_details(self) -> Gtk.Widget:
        self._details_stack = Gtk.Stack()
        placeholder = Adw.StatusPage(
            icon_name="view-grid-symbolic",
            title="Select an app",
            description="Installed AppImages will show their icon, name, categories, and sandbox settings here.",
        )
        self._details_stack.add_named(placeholder, "empty")

        details_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._detail_icon_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self._detail_icon_box.set_halign(Gtk.Align.CENTER)
        self._detail_icon_box.set_margin_top(16)
        details_box.append(self._detail_icon_box)

        page = Adw.PreferencesPage()
        hero = Adw.PreferencesGroup()
        self._detail_name = Adw.EntryRow(title="Name")
        self._detail_comment = Adw.EntryRow(title="Comment")
        self._detail_version = Adw.ActionRow(title="Version")
        self._detail_file = Adw.ActionRow(title="AppImage")
        self._detail_categories = Adw.EntryRow(title="Categories")
        self._save_meta = Gtk.Button(label="Save")
        self._save_meta.add_css_class("flat")
        self._save_meta.connect("clicked", self._save_details)
        self._detail_categories.add_suffix(self._save_meta)
        hero.add(self._detail_name)
        hero.add(self._detail_comment)
        hero.add(self._detail_version)
        hero.add(self._detail_file)
        hero.add(self._detail_categories)
        page.add(hero)
        page.set_vexpand(True)
        details_box.set_vexpand(True)
        details_box.append(page)

        sandbox = Adw.PreferencesGroup(title="Sandbox")
        self._sandbox = Adw.SwitchRow(title="Run sandboxed")
        self._network = Adw.SwitchRow(title="Allow network")
        self._home = Adw.SwitchRow(title="Allow home directory access")
        self._sandbox.connect("notify::active", self._on_sandbox_changed)
        self._network.connect("notify::active", self._on_sandbox_changed)
        self._home.connect("notify::active", self._on_sandbox_changed)
        sandbox.add(self._sandbox)
        sandbox.add(self._network)
        sandbox.add(self._home)
        page.add(sandbox)

        actions = Adw.PreferencesGroup()
        self._update_row = Adw.ActionRow(title="Updates", subtitle="Embedded update info is checked against GitHub or a download URL")
        check_btn = Gtk.Button(label="Check")
        check_btn.add_css_class("flat")
        check_btn.connect("clicked", lambda *_: self._check_selected_update())
        self._update_row.add_suffix(check_btn)
        self._update_btn = Gtk.Button(label="Update")
        self._update_btn.add_css_class("suggested-action")
        self._update_btn.set_sensitive(False)
        self._update_btn.connect("clicked", lambda *_: self._apply_selected_update())
        self._update_row.add_suffix(self._update_btn)
        actions.add(self._update_row)

        launch = Adw.ButtonRow(title="Launch")
        launch.connect("activated", self._launch_selected)
        uninstall = Adw.ButtonRow(title="Uninstall")
        uninstall.add_css_class("destructive-action")
        uninstall.connect("activated", self._confirm_uninstall)
        actions.add(launch)
        actions.add(uninstall)
        page.add(actions)

        self._pending_update = None
        self._details_stack.add_named(details_box, "details")
        return self._details_stack

    def reload(self, select_id: str | None = None) -> None:
        self._apps = list_installed()
        self._refresh_categories()
        self._fill_list(select_id)

    def _refresh_categories(self) -> None:
        names = ["All categories"]
        seen: set[str] = set()
        for app in self._apps:
            for category in app.categories:
                if category not in seen:
                    seen.add(category)
                    names.append(category)
        selected = self._category.get_selected()
        self._category.set_model(Gtk.StringList.new(names))
        if selected < len(names):
            self._category.set_selected(selected)

    def _fill_list(self, select_id: str | None = None) -> None:
        query = self._search.get_text().strip().lower()
        selected_item = self._category.get_selected_item()
        category = selected_item.get_string() if selected_item is not None else "All categories"
        while (row := self._list.get_row_at_index(0)) is not None:
            self._list.remove(row)

        shown: list[InstalledApp] = []
        for app in self._apps:
            if query and query not in app.name.lower():
                continue
            if category != "All categories" and category not in app.categories:
                continue
            shown.append(app)
            row = Gtk.ListBoxRow()
            row.app = app  # type: ignore[attr-defined]
            layout = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            layout.set_margin_start(6)
            layout.set_margin_end(6)
            layout.set_margin_top(6)
            layout.set_margin_bottom(6)
            layout.append(icon_image(app.icon_path, 32))
            labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            name = Gtk.Label(label=app.name, xalign=0)
            name.add_css_class("heading")
            subtitle = Gtk.Label(label=app.version or "AppImage", xalign=0)
            subtitle.add_css_class("dim-label")
            labels.append(name)
            labels.append(subtitle)
            layout.append(labels)
            row.set_child(layout)
            self._list.append(row)

        self._sidebar_stack.set_visible_child_name("list" if self._apps else "empty")
        if not shown:
            self._show_details(None)
            return
        target = 0
        if select_id:
            for index, app in enumerate(shown):
                if app.app_id == select_id:
                    target = index
                    break
        self._list.select_row(self._list.get_row_at_index(target))

    def _on_row_selected(self, _list: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        app = getattr(row, "app", None) if row is not None else None
        self._show_details(app)

    def _show_details(self, app: InstalledApp | None) -> None:
        self._selected = app
        self._pending_update = None
        self._update_btn.set_sensitive(False)
        if app is None:
            self._details_stack.set_visible_child_name("empty")
            return
        self._loading_details = True
        self._details_stack.set_visible_child_name("details")
        child = self._detail_icon_box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self._detail_icon_box.remove(child)
            child = next_child
        self._detail_icon_box.append(icon_image(app.icon_path, 96))
        self._detail_name.set_text(app.name)
        self._detail_comment.set_text(app.comment)
        self._detail_version.set_subtitle(app.version or "Unknown")
        self._detail_file.set_subtitle(str(app.appimage_path))
        self._detail_categories.set_text(";".join(app.categories))
        self._sandbox.set_active(app.sandbox.enabled)
        self._network.set_active(app.sandbox.network)
        self._home.set_active(app.sandbox.home)
        self._network.set_sensitive(app.sandbox.enabled)
        self._home.set_sensitive(app.sandbox.enabled)
        subtitle = "No embedded update information"
        if app.update_info:
            subtitle = app.update_info
        self._update_row.set_subtitle(subtitle)
        self._loading_details = False

    def _save_details(self, *_args) -> None:
        if self._selected is None:
            return
        categories = [part.strip() for part in self._detail_categories.get_text().split(";") if part.strip()]
        update_installed(
            self._selected,
            name=self._detail_name.get_text(),
            comment=self._detail_comment.get_text(),
            categories=categories,
        )
        self.toast("Details saved")
        self.reload(self._selected.app_id)

    def _on_sandbox_changed(self, *_args) -> None:
        if self._loading_details or self._selected is None:
            return
        enabled = self._sandbox.get_active()
        self._network.set_sensitive(enabled)
        self._home.set_sensitive(enabled)
        options = SandboxOptions(
            enabled=enabled,
            network=self._network.get_active(),
            home=self._home.get_active(),
        )
        update_installed(self._selected, sandbox=options)
        self._selected = find_installed(self._selected.app_id) or self._selected

    def _open_file(self, *_args) -> None:
        dialog = Gtk.FileDialog(title="Select AppImage")
        filt = Gtk.FileFilter()
        filt.set_name("AppImage")
        filt.add_pattern("*.AppImage")
        filt.add_pattern("*.appimage")
        filt.add_mime_type("application/vnd.appimage")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filt)
        dialog.set_filters(filters)
        dialog.set_default_filter(filt)
        dialog.open(self, None, self._on_file_chosen)

    def _on_file_chosen(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return
        if file is None:
            return
        path = file.get_path()
        if path:
            self._inspect_path(Path(path))

    def _on_drop(self, _target, value, _x, _y) -> bool:
        files = value.get_files()
        if not files:
            return False
        path = files[0].get_path()
        if path:
            self._inspect_path(Path(path))
            return True
        return False

    def _inspect_path(self, path: Path) -> None:
        if self._busy:
            return
        self._busy = True
        self.toast("Reading AppImage…")
        run_async(
            lambda: inspect_appimage(path),
            self._on_inspected,
            self._on_error,
        )

    def open_appimage(self, path: Path) -> None:
        self._inspect_path(path)

    def _on_inspected(self, inspected: InspectedAppImage) -> None:
        self._busy = False
        dialog = InstallDialog(inspected, self._do_install)
        dialog.present(self)

    def _do_install(self, request: InstallRequest) -> None:
        self._busy = True

        def work():
            try:
                return install_app(request)
            finally:
                request.inspected.cleanup()

        run_async(work, self._on_installed, self._on_error)

    def _on_installed(self, app: InstalledApp) -> None:
        self._busy = False
        self.toast(f"Installed {app.name}")
        self.reload(app.app_id)

    def _launch_selected(self, *_args) -> None:
        if self._selected is None:
            return
        try:
            target = self._selected.exec_path
            if not target.exists():
                raise AppImageError("Installed AppImage is missing")
            spawn_host([str(target)])
        except Exception as exc:  # noqa: BLE001
            self._on_error(exc)

    def _confirm_uninstall(self, *_args) -> None:
        app = self._selected
        if app is None:
            return
        dialog = Adw.AlertDialog.new(f"Uninstall {app.name}?", "This removes the AppImage, icon, and menu entry created by this installer.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("uninstall", "Uninstall")
        dialog.set_response_appearance("uninstall", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", self._on_uninstall_response)
        dialog.present(self)

    def _on_uninstall_response(self, _dialog, response: str) -> None:
        if response != "uninstall" or self._selected is None:
            return
        try:
            uninstall_app(self._selected)
        except Exception as exc:  # noqa: BLE001
            self._on_error(exc)
            return
        self.toast("Uninstalled")
        self.reload()

    def _check_selected_update(self) -> None:
        app = self._selected
        if app is None:
            return
        self.toast("Checking for updates…")
        run_async(
            lambda: check_for_update(app.appimage_path, app.update_info, app.sha256),
            self._on_update_checked,
            self._on_error,
        )

    def _on_update_checked(self, result) -> None:
        self._pending_update = result if result.available else None
        self._update_btn.set_sensitive(bool(result.available and result.download_url))
        self._update_row.set_subtitle(result.message)
        self.toast(result.message)

    def _apply_selected_update(self) -> None:
        app = self._selected
        result = self._pending_update
        if app is None or result is None or not result.download_url:
            return
        dest = Path(GLib.get_tmp_dir()) / (result.filename or f"{app.app_id}.AppImage")
        self.toast("Downloading update…")
        self._busy = True

        def work():
            download_file(result.download_url, dest)
            inspected = inspect_appimage(dest)
            request = InstallRequest(
                inspected=inspected,
                name=app.name,
                comment=app.comment,
                categories=app.categories,
                sandbox=app.sandbox,
                replace_id=app.app_id,
            )
            installed = install_app(request)
            dest.unlink(missing_ok=True)
            return installed

        run_async(work, self._on_installed, self._on_error)

    def _check_all_updates(self, *_args) -> None:
        apps = list(self._apps)
        if not apps:
            self.toast("No installed AppImages")
            return

        def work():
            found = []
            for app in apps:
                result = check_for_update(app.appimage_path, app.update_info, app.sha256)
                if result.available:
                    found.append(f"{app.name}: {result.message}")
            return found

        def done(found: list[str]) -> None:
            if not found:
                self.toast("No updates found")
                return
            self.toast(f"{len(found)} update(s) available")
            if self._selected is not None:
                self._check_selected_update()

        self.toast("Checking all apps…")
        run_async(work, done, self._on_error)

    def _open_apps_folder(self, *_args) -> None:
        applications_dir().mkdir(parents=True, exist_ok=True)
        Gtk.UriLauncher.new(applications_dir().as_uri()).launch(self, None, None)

    def _about(self, *_args) -> None:
        dialog = Adw.AboutDialog(
            application_name=APP_NAME,
            application_id=APP_ID,
            application_icon=APP_ID,
            version=__version__,
            developer_name="keuvy",
            comments="Install AppImages as native Linux applications, with categories, updates, and optional sandboxing.",
            website="https://github.com/keuvy/appimage-installer",
        )
        dialog.present(self)

    def _on_error(self, exc: BaseException) -> None:
        self._busy = False
        self.toast(str(exc) or exc.__class__.__name__)

    def toast(self, message: str) -> None:
        self._toast.add_toast(Adw.Toast.new(message))
