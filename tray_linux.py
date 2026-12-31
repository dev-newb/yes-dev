"""Optional GTK 3 tray for an X11 panel with a notification area."""
import math
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk


class Tray:
    def __init__(self, engine, interval_ms, log_path):
        self.engine = engine
        self.interval_ms = interval_ms
        self.log_path = log_path
        self.icon = Gtk.StatusIcon()
        self.menu = Gtk.Menu()
        self.status = Gtk.MenuItem()
        self.status.set_sensitive(False)
        self.menu.append(self.status)
        self.pause = self.check_item("Pause approvals", False)
        self.observe = self.check_item("Observe only", engine.observe)
        self.menu.append(Gtk.SeparatorMenuItem())
        self.item("Open log", self.open_log)
        self.item("Quit", lambda *_: Gtk.main_quit())
        self.menu.show_all()
        self.icon.connect("popup-menu", self.popup)
        self.icon.connect("activate", lambda *_: self.popup(self.icon, 0, Gtk.get_current_event_time()))
        self.refresh()
        self.icon.set_visible(True)

    def check_item(self, label, active):
        item = Gtk.CheckMenuItem.new_with_label(label)
        item.set_active(active)
        item.connect("toggled", self.change_mode)
        self.menu.append(item)
        return item

    def item(self, label, callback):
        item = Gtk.MenuItem.new_with_label(label)
        item.connect("activate", callback)
        self.menu.append(item)

    def change_mode(self, *_):
        self.engine.paused = self.pause.get_active()
        self.engine.observe = self.observe.get_active()
        self.refresh()

    def open_log(self, *_):
        try:
            Gtk.show_uri_on_window(None, self.log_path.resolve().as_uri(), Gtk.get_current_event_time())
        except GLib.Error as error:
            self.status.set_label(f"Cannot open log: {error.message}")

    def popup(self, icon, button, timestamp):
        self.refresh()
        self.menu.popup(None, None, Gtk.StatusIcon.position_menu, icon, button, timestamp)

    def refresh(self):
        remaining = math.ceil(self.engine.resume_at - time.monotonic())
        if self.engine.paused:
            state, image = "Paused", "media-playback-pause"
        elif self.engine.observe:
            state, image = "Observe only", "edit-find"
        elif remaining > 0:
            state, image = f"Burst pause ({remaining}s)", "media-playback-pause"
        elif self.engine.failed:
            state, image = "Check log", "dialog-warning"
        else:
            state, image = "On", "emblem-default"
        label = f"Yes, Dev — {state} · Approved: {self.engine.count}"
        if self.status.get_label() != label:
            self.status.set_label(label)
            self.icon.set_tooltip_text(label)
            self.icon.set_from_icon_name(image)

    def tick(self):
        self.engine.tick()
        self.refresh()
        return True

    def run(self):
        timer = GLib.timeout_add(self.interval_ms, self.tick)
        try:
            Gtk.main()
        finally:
            GLib.source_remove(timer)
            self.icon.set_visible(False)
