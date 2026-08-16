from __future__ import annotations

from collections.abc import Callable

from gi.repository import Adw, Gtk

from appimage_installer.core.desktop import STANDARD_CATEGORIES
from appimage_installer.core.extract import InspectedAppImage
from appimage_installer.core.install import InstallRequest
from appimage_installer.core.sandbox import SandboxOptions
from appimage_installer.widgets import icon_image


class InstallDialog(Adw.Dialog):
    def __init__(self, inspected: InspectedAppImage, on_confirm: Callable[[InstallRequest], None]) -> None:
        super().__init__()
        self._inspected = inspected
        self._on_confirm = on_confirm
        self._confirmed = False
        self.set_title("Install AppImage")
        self.set_content_width(560)
        self.set_content_height(720)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar())

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_start(16)
        content.set_margin_end(16)
        content.set_margin_top(8)
        content.set_margin_bottom(8)

        icon = icon_image(inspected.icon_path, 96)
        icon.set_halign(Gtk.Align.CENTER)
        content.append(icon)

        source = Gtk.Label(label=inspected.source.name)
        source.add_css_class("dim-label")
        content.append(source)

        group = Adw.PreferencesGroup()
        self._name = Adw.EntryRow(title="Name")
        self._name.set_text(inspected.name)
        self._comment = Adw.EntryRow(title="Comment")
        self._comment.set_text(inspected.desktop.comment)
        self._version = Adw.ActionRow(title="Version", subtitle=inspected.version or "Unknown")
        self._categories = Adw.EntryRow(title="Categories")
        self._categories.set_text(";".join(inspected.desktop.categories or ["Utility"]))
        group.add(self._name)
        group.add(self._comment)
        group.add(self._version)
        group.add(self._categories)
        content.append(group)

        chips = Gtk.FlowBox()
        chips.set_selection_mode(Gtk.SelectionMode.NONE)
        chips.set_max_children_per_line(4)
        for category in STANDARD_CATEGORIES:
            button = Gtk.ToggleButton(label=category)
            button.add_css_class("pill")
            if category in inspected.desktop.categories:
                button.set_active(True)
            button.connect("toggled", self._on_category_toggled, category)
            chips.append(button)
        content.append(chips)

        sandbox_group = Adw.PreferencesGroup(title="Sandbox")
        sandbox_group.set_description("Optional bubblewrap isolation when the app is launched")
        self._sandbox = Adw.SwitchRow(title="Run sandboxed")
        self._network = Adw.SwitchRow(title="Allow network", active=True)
        self._home = Adw.SwitchRow(title="Allow home directory access")
        self._network.set_sensitive(False)
        self._home.set_sensitive(False)
        self._sandbox.connect("notify::active", self._on_sandbox_toggle)
        sandbox_group.add(self._sandbox)
        sandbox_group.add(self._network)
        sandbox_group.add(self._home)
        content.append(sandbox_group)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        scrolled.set_min_content_height(480)
        scrolled.set_child(content)
        toolbar.set_content(scrolled)

        install = Gtk.Button(label="Install")
        install.add_css_class("suggested-action")
        install.add_css_class("pill")
        install.set_halign(Gtk.Align.CENTER)
        install.set_margin_top(8)
        install.set_margin_bottom(16)
        install.connect("clicked", self._confirm)
        footer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        footer.append(install)
        toolbar.add_bottom_bar(footer)

        self.set_child(toolbar)
        self.connect("closed", self._on_closed)

    def _on_sandbox_toggle(self, *_args) -> None:
        active = self._sandbox.get_active()
        self._network.set_sensitive(active)
        self._home.set_sensitive(active)

    def _on_category_toggled(self, button: Gtk.ToggleButton, category: str) -> None:
        current = [part for part in self._categories.get_text().split(";") if part]
        if button.get_active() and category not in current:
            current.append(category)
        elif not button.get_active() and category in current:
            current.remove(category)
        self._categories.set_text(";".join(current))

    def _confirm(self, *_args) -> None:
        categories = [part.strip() for part in self._categories.get_text().split(";") if part.strip()]
        request = InstallRequest(
            inspected=self._inspected,
            name=self._name.get_text().strip() or self._inspected.name,
            comment=self._comment.get_text().strip(),
            categories=categories or ["Utility"],
            sandbox=SandboxOptions(
                enabled=self._sandbox.get_active(),
                network=self._network.get_active(),
                home=self._home.get_active(),
            ),
        )
        self._confirmed = True
        self._on_confirm(request)
        self.close()

    def _on_closed(self, *_args) -> None:
        if not self._confirmed:
            self._inspected.cleanup()
