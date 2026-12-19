"""A window with two text fields, and a second window. Commands arrive on stdin; contents go to files."""
import sys
import gi
version = sys.argv[1]
gi.require_version('Gtk', version)
from gi.repository import GLib, Gtk
new = version == '4.0'
def put(parent, child):
    parent.append(child) if new else parent.pack_start(child, False, False, 0)
def window(title, names):
    w, box = Gtk.Window(title=title), Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    w.set_default_size(300, 200)
    w.set_child(box) if new else w.add(box)
    fields = []
    for name in names:
        entry = Gtk.Entry()
        entry.connect('changed', lambda e, n=name: open(f'/t/text-{n}', 'w').write(e.get_text()))
        put(box, entry)
        fields.append(entry)
    w.present() if new else w.show_all()
    return w, fields
b, (b1,) = window('winB', ['B'])
a, (a1, a2) = window('winA', ['A', 'A2'])
a1.grab_focus()
def command(*_):
    word = sys.stdin.readline().strip()
    if word == 'field':
        a2.grab_focus()
    elif word == 'first':
        a1.grab_focus()
    elif word == 'close':
        a.destroy()
    return bool(word)
GLib.io_add_watch(sys.stdin, GLib.IO_IN, command)
GLib.MainLoop().run()
