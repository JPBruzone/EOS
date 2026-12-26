#!/usr/bin/env python3
"""EOS greeter: GTK3 frontend for greetd. Demo never authenticates."""
import argparse
import json
import os
import pwd
import socket
import struct
import subprocess
import sys
from pathlib import Path

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib

CSS_PATH = '/etc/greetd/eos-greeter.css'


def users():
    items = sorted({u.pw_name for u in pwd.getpwall()
                    if 1000 <= u.pw_uid < 60000 and u.pw_shell not in ('/usr/bin/nologin', '/bin/false')})
    return items or [os.environ.get('USER', 'user')]


class Greetd:
    def __init__(self):
        name = os.environ.get('GREETD_SOCK')
        if not name:
            raise RuntimeError('GREETD_SOCK is missing. Run the real greeter through greetd.')
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(15)
        self.sock.connect(name)

    def receive_exactly(self, n):
        data = b''
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise ConnectionError('greetd disconnected')
            data += chunk
        return data

    def request(self, payload):
        raw = json.dumps(payload).encode('utf-8')
        self.sock.sendall(struct.pack('=I', len(raw)) + raw)
        length = struct.unpack('=I', self.receive_exactly(4))[0]
        if length > 1024 * 1024:
            raise ValueError('Unexpected greetd message size')
        return json.loads(self.receive_exactly(length).decode('utf-8'))

    def close(self):
        self.sock.close()


class Greeter(Gtk.Application):
    def __init__(self, demo):
        super().__init__(application_id='org.eos.GreeterDemo' if demo else 'org.eos.Greeter')
        self.demo = demo
        self.username = users()[0]
        self.conversation = None
        self.awaiting_prompt = None
        self.initial_password_sent = False
        self.client = None

    def do_activate(self):
        display = Gdk.Screen.get_default()
        provider = Gtk.CssProvider()
        css = Path(CSS_PATH)
        if not css.exists():
            css = Path(__file__).with_name('eos-greeter.css')
        provider.load_from_path(str(css))
        Gtk.StyleContext.add_provider_for_screen(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.window = Gtk.ApplicationWindow(application=self)
        self.window.get_style_context().add_class('eos-window')
        self.window.set_title('EOS Login Preview' if self.demo else 'EOS Login')
        self.window.set_default_size(980, 620)
        if not self.demo:
            self.window.fullscreen()

        overlay = Gtk.Overlay()
        self.window.add(overlay)

        form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        form.get_style_context().add_class('login-form')
        form.set_halign(Gtk.Align.CENTER)
        form.set_valign(Gtk.Align.CENTER)

        user_button = Gtk.Button()
        user_button.get_style_context().add_class('username-button')
        user_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        avatar = Gtk.Image.new_from_icon_name('avatar-default-symbolic', Gtk.IconSize.BUTTON)
        avatar.set_pixel_size(22)
        user_row.pack_start(avatar, False, False, 0)
        self.user_label = Gtk.Label(label=self.username)
        user_row.pack_start(self.user_label, False, False, 0)
        user_button.add(user_row)
        form.pack_start(user_button, False, False, 0)

        popover = Gtk.Popover.new(user_button)
        options = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for name in users():
            btn = Gtk.Button(label=name)
            btn.connect('clicked', self.choose_user, name, popover)
            options.pack_start(btn, False, False, 0)
        popover.add(options)
        user_button.connect('clicked', lambda *_: popover.popup())

        entry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        entry_row.get_style_context().add_class('password-wrap')
        lock = Gtk.Image.new_from_icon_name('changes-prevent-symbolic', Gtk.IconSize.BUTTON)
        lock.set_pixel_size(18)
        entry_row.pack_start(lock, False, False, 0)
        self.password = Gtk.Entry()
        self.password.set_visibility(False)
        self.password.set_placeholder_text('')
        self.password.set_hexpand(True)
        self.password.connect('activate', lambda *_: self.login())
        self.password.get_style_context().add_class('password-field')
        entry_row.pack_start(self.password, True, True, 0)
        form.pack_start(entry_row, False, False, 0)

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        buttons.set_halign(Gtk.Align.CENTER)
        login = Gtk.Button(label='Login')
        login.get_style_context().add_class('login-button')
        login.connect('clicked', lambda *_: self.login())
        cancel = Gtk.Button(label='Cancel')
        cancel.get_style_context().add_class('cancel-button')
        cancel.connect('clicked', lambda *_: self.cancel())
        buttons.pack_start(login, False, False, 0)
        buttons.pack_start(cancel, False, False, 0)
        form.pack_start(buttons, False, False, 0)

        self.status = Gtk.Label(label='')
        self.status.get_style_context().add_class('status-label')
        self.status.set_line_wrap(True)
        self.status.set_justify(Gtk.Justification.CENTER)
        form.pack_start(self.status, False, False, 0)
        overlay.add(form)

        power = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        power.get_style_context().add_class('power-controls')
        power.set_halign(Gtk.Align.START)
        power.set_valign(Gtk.Align.END)
        for label, icon, action in [('Shut down', 'system-shutdown-symbolic', 'poweroff'),
                                    ('Restart', 'view-refresh-symbolic', 'reboot')]:
            b = Gtk.Button()
            b.get_style_context().add_class('power-button')
            b.set_tooltip_text(label)
            b.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
            b.connect('clicked', self.confirm_power, action, label)
            power.pack_start(b, False, False, 0)
        overlay.add_overlay(power)

        self.window.connect('key-press-event', self.on_key)
        self.window.show_all()
        self.window.present()
        GLib.idle_add(self.password.grab_focus)

    def on_key(self, widget, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.demo:
                self.window.close()
            else:
                self.cancel()
            return True
        return False

    def choose_user(self, btn, name, popover):
        self.cancel()
        self.username = name
        self.user_label.set_text(name)
        popover.popdown()

    def cancel(self):
        self.password.set_text('')
        self.password.set_visibility(False)
        self.status.set_text('')
        if self.client is not None:
            try:
                self.client.request({'type': 'cancel_session'})
            except Exception:
                pass
            self.client.close()
            self.client = None
        self.awaiting_prompt = None
        self.initial_password_sent = False
        self.password.grab_focus()

    def login(self):
        if self.demo:
            self.status.set_text('Preview only — no authentication performed.')
            self.password.set_text('')
            return
        response_text = self.password.get_text()
        if not response_text and self.awaiting_prompt is None:
            self.password.grab_focus()
            return
        self.password.set_text('')
        try:
            if self.client is None:
                self.client = Greetd()
                result = self.client.request({'type': 'create_session', 'username': self.username})
                self.initial_password_sent = False
            else:
                result = self.client.request({'type': 'post_auth_message_response', 'response': response_text})
                self.awaiting_prompt = None
            self.progress(result, response_text)
        except Exception as exc:
            self.status.set_text(f'Login unavailable: {exc}')
            self.cancel_client()

    def cancel_client(self):
        if self.client:
            try:
                self.client.request({'type': 'cancel_session'})
            except Exception:
                pass
            self.client.close()
        self.client = None
        self.awaiting_prompt = None
        self.initial_password_sent = False

    def progress(self, result, password_text):
        while True:
            typ = result.get('type')
            if typ == 'error':
                self.status.set_text('Authentication failed. Try again.' if result.get('error_type') == 'auth_error'
                                     else result.get('description', 'Login error'))
                self.cancel_client()
                self.password.grab_focus()
                return
            if typ == 'success':
                result = self.client.request({'type': 'start_session', 'cmd': ['dbus-run-session', 'sway'], 'env': []})
                if result.get('type') == 'success':
                    self.client.close()
                    self.client = None
                    self.window.close()  # greetd starts Sway after the greeter exits
                    return
                self.status.set_text(result.get('description', 'Could not start Sway'))
                self.cancel_client()
                return
            if typ != 'auth_message':
                raise ValueError('Unexpected authentication response')
            kind = result.get('auth_message_type')
            message = result.get('auth_message', '')
            if kind in ('info', 'error'):
                self.status.set_text(message)
                result = self.client.request({'type': 'post_auth_message_response'})
                continue
            if kind == 'secret' and not self.initial_password_sent and password_text:
                self.initial_password_sent = True
                result = self.client.request({'type': 'post_auth_message_response', 'response': password_text})
                continue
            self.awaiting_prompt = kind
            self.password.set_visibility(kind == 'visible')
            self.status.set_text(message if kind == 'visible' else '')
            self.password.grab_focus()
            return

    def confirm_power(self, button, action, label):
        dialog = Gtk.Window(transient_for=self.window, modal=True, title=label)
        dialog.set_default_size(280, 120)
        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        layout.set_margin_top(18)
        layout.set_margin_bottom(18)
        layout.set_margin_start(18)
        layout.set_margin_end(18)
        layout.pack_start(Gtk.Label(label=f'{label} this computer?'), False, False, 0)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        no = Gtk.Button(label='Cancel')
        no.connect('clicked', lambda *_: dialog.close())
        yes = Gtk.Button(label=label)
        yes.connect('clicked', self.do_power, dialog, action)
        buttons.pack_start(no, False, False, 0)
        buttons.pack_start(yes, False, False, 0)
        layout.pack_start(buttons, False, False, 0)
        dialog.add(layout)
        dialog.show_all()
        dialog.present()

    def do_power(self, button, dialog, action):
        dialog.close()
        if self.demo:
            self.status.set_text('Preview only — power actions disabled.')
            return
        try:
            subprocess.Popen(['/usr/bin/systemctl', action])
        except OSError as exc:
            self.status.set_text(f'Power command failed: {exc}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--demo', action='store_true', help='Windowed preview; no real login or power actions')
    args = parser.parse_args()
    application = Greeter(args.demo)
    return application.run([])


if __name__ == '__main__':
    sys.exit(main())
