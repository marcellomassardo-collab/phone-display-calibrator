"""The window: choose display, connect phone, measure, choose, apply."""
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import cv2
import numpy as np

from . import APP_NAME, __version__, core, displays, link
from .words import t

GAMMAS = ('1.8', '2.0', '2.2', '2.4')


def resource(name):
    return os.path.join(getattr(sys, '_MEIPASS', None) and os.path.join(sys._MEIPASS, 'pdc') or os.path.dirname(os.path.abspath(__file__)), 'data', name)


def explain(e):
    if isinstance(e, core.MeasureError):
        return t(e.code, **e.kw)
    if isinstance(e, link.LinkError):
        return t('phone_error' if e.code == 'phone' else e.code, detail=e.detail)
    if isinstance(e, OSError) and str(e) in ('driver_refused', 'hdr_needs_windows_11', 'hdr_not_here', 'profile_not_active'):
        return t(str(e))
    return t('other', detail=f'{type(e).__name__}: {e}')


class Rig:
    """the card on the display + the phone in front of it; called from the measuring thread"""

    def __init__(self, app, display, phone):
        self.app, self.d, self.phone = app, display, phone
        self.limits, self.refresh, self.stop, self.said, self.quiet = phone.limits, display.refresh, False, None, False
        self.card = core.Card(display.w, display.h)
        app.ui(self._open)

    def _open(self):
        d, w = self.d, tk.Toplevel(self.app.root)
        w.withdraw()
        w.overrideredirect(True)
        w.geometry(f'{d.w}x{d.h}+{d.x}+{d.y}')
        w.config(cursor='none', bg='black')
        c = tk.Canvas(w, width=d.w, height=d.h, highlightthickness=0, bg='black')
        c.pack()
        im = self.card.image()
        self.photo = tk.PhotoImage(data=cv2.imencode('.png', im)[1].tobytes(), format='png', master=w)
        c.create_image(0, 0, image=self.photo, anchor='nw')
        x, y, pw, ph = self.card.patch
        self.rect = c.create_rectangle(x, y, x + pw, y + ph, width=0, fill='#000000')
        self.words = c.create_text(d.w // 2, (y + ph + d.h) // 2, text=t('find'), fill='#8c8c8c', width=int(d.w * .6), justify='center', font=('Segoe UI' if os.name == 'nt' else 'Helvetica', -max(16, d.h // 28)))
        w.bind('<Escape>', self.cancel)
        w.deiconify()
        w.attributes('-topmost', True)
        w.lift()
        w.focus_force()
        self.w, self.c = w, c

    def cancel(self, *_):
        self.stop = True

    def cancelled(self):
        return self.stop

    def show(self, rgb, wait=.25):
        self.app.ui(lambda: (self.c.itemconfig(self.rect, fill='#%02x%02x%02x' % tuple(rgb)), self.w.update_idletasks()))
        time.sleep(wait)

    def say(self, code, **kw):
        s = t(code, corners=', '.join(t(f'c{i}') for i in kw['corners'])) if 'corners' in kw else t(code)
        if s != self.said:
            self.said = s
            self.app.ui(lambda: self.c.itemconfig(self.words, text=s))
            self.phone.say(s)
            if code == 'hold':
                time.sleep(2)
                self.app.ui(lambda: self.c.itemconfig(self.words, text=''))

    def lock(self):
        self.phone.lock()

    def shoot(self, *a):
        return self.phone.shoot(*a)

    def close(self):
        self.app.ui(self.w.destroy)


class App:
    def __init__(self, backend=None, phone_factory=None):
        self.backend, self.phone_factory = backend or displays.backend(), phone_factory
        self.folder = displays.data_dir()
        self.calls, self.token, self.busy = queue.Queue(), None, False
        self.main = threading.get_ident()
        r = self.root = tk.Tk()
        r.title(f'{APP_NAME} {__version__}')
        try:
            r.iconphoto(True, tk.PhotoImage(file=resource('icon.png')))
        except tk.TclError:
            pass
        k = r.winfo_fpixels('1i') / 96 if os.name == 'nt' else 1
        r.tk.call('tk', 'scaling', r.winfo_fpixels('1i') / 72)
        self.k = max(k, 1)
        if os.name == 'nt':
            ttk.Style().theme_use('vista')
        r.minsize(int(660 * self.k), int(520 * self.k))
        r.protocol('WM_DELETE_WINDOW', self.quit)
        self.page = None
        self.home()
        self._pump()

    # -- the measuring thread asks the window thread to do things
    def ui(self, f):
        if threading.get_ident() == self.main:
            return f()
        done, box = threading.Event(), []

        def call():
            try:
                box.append((f(), None))
            except Exception as e:  # noqa: BLE001
                box.append((None, e))
            done.set()
        self.calls.put(call)
        done.wait()
        if box[0][1]:
            raise box[0][1]
        return box[0][0]

    def _pump(self):
        try:
            while True:
                self.calls.get_nowait()()
        except queue.Empty:
            pass
        self.timer = self.root.after(5, self._pump)

    def quit(self):
        if not self.busy:
            self.root.after_cancel(self.timer)
            self.root.destroy()

    def _new_page(self):
        if self.page:
            self.page.destroy()
        p = self.page = ttk.Frame(self.root, padding=int(20 * self.k))
        p.pack(fill='both', expand=True)
        return p

    def _head(self, p, text):
        ttk.Label(p, text=text, font=('TkDefaultFont', 16, 'bold')).pack(anchor='w', pady=(0, 10))

    # -- page 1
    def home(self, message=''):
        p = self._new_page()
        self._head(p, t('title'))
        ttk.Label(p, text=t('display')).pack(anchor='w')
        self.found = self.backend.list()
        names = [f'{d.name}  {d.w}×{d.h}, {d.refresh:.0f} Hz' + (f', {t("hdr")}' if d.hdr else '') + (f'  ({t("on")})' if displays.remembered(d) else '') for d in self.found]
        self.pick = ttk.Combobox(p, values=names, state='readonly', width=70)
        self.pick.pack(anchor='w', fill='x', pady=(2, 12))
        if names:
            self.pick.current(len(names) - 1)
        self.pick.bind('<<ComboboxSelected>>', lambda e: self._buttons())
        ttk.Label(p, text=t('phone')).pack(anchor='w')
        self.status = ttk.Label(p, text='…', wraplength=int(600 * self.k))
        self.status.pack(anchor='w', pady=(2, 4))
        self.adb_button = ttk.Button(p, text=t('get_adb'), command=self.fetch_adb)
        self.before = ttk.Label(p, text=t('before'), wraplength=int(600 * self.k), justify='left')
        self.before.pack(anchor='w', pady=(14, 14))
        row = ttk.Frame(p)
        row.pack(anchor='w', fill='x')
        self.go = ttk.Button(row, text=t('start'), command=self.start, state='disabled')
        self.go.pack(side='left')
        ttk.Button(row, text=t('refresh'), command=self.home).pack(side='left', padx=8)
        self.old = ttk.Button(row, text=t('saved'), command=self.use_saved)
        self.orig = ttk.Button(row, text=t('original'), command=lambda: self.remove(home=True))
        self.message = ttk.Label(p, text=message, wraplength=int(600 * self.k), font=('TkDefaultFont', 10, 'bold'))
        self.message.pack(anchor='w', pady=(14, 0))
        self.serial = None
        self._buttons()
        threading.Thread(target=self._watch, args=(p,), daemon=True).start()

    def display(self):
        i = self.pick.current()
        return self.found[i] if 0 <= i < len(self.found) else None

    def _buttons(self):
        d = self.display()
        for b, on in ((self.old, d and os.path.exists(self._file(d))), (self.orig, d and displays.remembered(d))):
            b.pack(side='left', padx=(0, 8)) if on else b.pack_forget()

    def _watch(self, page):
        """keeps looking at the cable while the first page is open"""
        while True:
            if self.phone_factory:
                state = ('ok', 'demo', 'demo')
            else:
                adb = link.find_adb(self.folder)
                if not adb:
                    state = ('no_adb',)
                else:
                    self.usb = link.Usb(adb)
                    ph = self.usb.phones()
                    good = [x for x in ph if x[1] == 'device']
                    state = ('ok', good[0][0], good[0][2]) if good else ('unauthorized',) if any(x[1] in ('unauthorized', 'authorizing') for x in ph) else ('offline',) if ph else ('no_phone',)

            def put():
                if self.page is not page:
                    return False
                self.serial = state[1] if state[0] == 'ok' else None
                self.status.config(text=t('phone_ok', name=state[2]) if self.serial else t(state[0]) + ('\n' + t('how') if state[0] == 'no_phone' else ''))
                self.adb_button.pack(anchor='w', before=self.before) if state[0] == 'no_adb' else self.adb_button.pack_forget()
                self.go.config(state='normal' if self.serial and self.display() else 'disabled')
                return True
            try:
                if not self.ui(put):
                    return
            except (tk.TclError, RuntimeError):
                return
            time.sleep(2)

    def fetch_adb(self):
        if not messagebox.askokcancel(APP_NAME, t('adb_licence')):
            return
        self.adb_button.config(state='disabled')

        def work():
            try:
                link.fetch_adb(self.folder)
            except Exception as e:  # noqa: BLE001
                m = str(e)
                self.ui(lambda: self.message.config(text=t('no_net', detail=m)))
            self.ui(lambda: self.adb_button.config(state='normal'))
        threading.Thread(target=work, daemon=True).start()

    # -- measuring
    def start(self):
        d, serial = self.display(), self.serial
        self.busy = True
        for b in (self.go, self.old, self.orig):
            b.config(state='disabled')
        self.message.config(text=t('opening'))
        threading.Thread(target=self._measure, args=(d, serial), daemon=True).start()

    def _measure(self, d, serial):
        phone = rig = port = token = None
        try:
            if self.phone_factory:
                phone = self.phone_factory(d)
            else:
                port = self.usb.prepare(serial, resource('phone-app.apk'))
                phone = link.Phone(port)
            token = self.backend.remove(d)                       # measure the display as it is
            rig = Rig(self, d, phone)
            r = core.calibrate(rig, d.signal())
            rig.say('done')
            time.sleep(1.5)
            data = {k: {str(v): list(map(float, p)) for v, p in r[k].items()} for k in ('before', 'after')}
            data.update(hdr=d.hdr, white=d.sdr_white, when=time.strftime('%Y-%m-%d %H:%M'), version=__version__)
            with open(self._file(d), 'w', encoding='utf-8') as f:
                json.dump(data, f)
            self.token = token
            after = lambda: self.result(d, data)
        except Exception as e:  # noqa: BLE001
            if token:
                try:
                    self.backend.restore(token)
                except OSError:
                    pass
            m = explain(e)
            after = lambda: self.home(m)
        for x in (rig, phone):
            if x:
                try:
                    x.close()
                except (OSError, tk.TclError):
                    pass
        if port:
            self.usb.leave(serial, port)
        self.busy = False
        self.ui(after)

    def _file(self, d):
        return os.path.join(self.folder, f'measure_{d.key}_{"hdr" if d.hdr else "sdr"}.json')

    def use_saved(self):
        d = self.display()
        try:
            with open(self._file(d), encoding='utf-8') as f:
                self.result(d, json.load(f))
        except (OSError, ValueError, KeyError) as e:
            self.home(explain(e))

    # -- page 2
    def result(self, d, data):
        sg = d.signal()
        before, after = ({int(v): np.array(p) for v, p in data[k].items()} for k in ('before', 'after'))
        self.response = core.Response(sg, before)
        b, a = core.summary(before, sg.luma), core.summary(after, sg.luma)
        p = self._new_page()
        self._head(p, f'{t("result")}: {d.name}')
        cols = ('level', 'light', 'target', 'after', 'hue0', 'hue1')
        tree = ttk.Treeview(p, columns=cols, show='headings', height=len(core.CHECK), selectmode='none')
        for c in cols:
            tree.heading(c, text=t(c))
            tree.column(c, width=int(96 * self.k), anchor='center')
        for v in core.CHECK:
            tree.insert('', 'end', values=(v, f'{b[v][0]:.2f}%', f'{100 * (v / 255) ** 2.2:.2f}%', f'{a[v][0]:.2f}%', f'{b[v][1]:.0f}%', f'{a[v][1]:.0f}%'))
        tree.pack(fill='x')
        ttk.Label(p, text=t('measured_at'), foreground='#666').pack(anchor='w', pady=(4, 12))
        ttk.Label(p, text=t('choose')).pack(anchor='w')
        self.gamma = tk.StringVar(value='2.2')
        for g in GAMMAS:
            ttk.Radiobutton(p, text=t('g' + g), value=g, variable=self.gamma).pack(anchor='w')
        row = ttk.Frame(p)
        row.pack(anchor='w', pady=12)
        ttk.Button(row, text=t('apply'), command=lambda: self.apply(d)).pack(side='left')
        ttk.Button(row, text=t('original'), command=lambda: self.remove(d)).pack(side='left', padx=8)
        ttk.Button(row, text=t('back'), command=self.home).pack(side='left')
        self.message = ttk.Label(p, text='', wraplength=int(600 * self.k), font=('TkDefaultFont', 10, 'bold'))
        self.message.pack(anchor='w')
        ttk.Label(p, text=t('note'), wraplength=int(600 * self.k), foreground='#666').pack(anchor='w', pady=(10, 0))

    def apply(self, d):
        g = float(self.gamma.get())
        try:
            self.backend.apply(d, self.response.curve(g), g, self.folder)
            self.message.config(text=t('applied'))
        except Exception as e:  # noqa: BLE001
            self.message.config(text=explain(e))

    def remove(self, d=None, home=False):
        self.backend.remove(d or self.display())
        self.home(t('removed')) if home else self.message.config(text=t('removed'))


def selftest():
    """used by the build machines: is everything inside the package?"""
    im = core.Card(1280, 720).image()
    assert len(core.Card.find(im.astype(float))) == 4
    assert os.path.getsize(resource('phone-app.apk')) > 5000
    s = displays.backend()
    print(APP_NAME, __version__, 'displays:', [(d.name, d.w, d.h, d.hdr) for d in s.list()], 'Tk', tk.TkVersion)


def main():
    if os.name == 'nt':
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except OSError:
            pass
    if '--apply' in sys.argv:
        time.sleep(4)
        displays.backend().at_login()
    elif '--remove-all' in sys.argv:
        b = displays.backend()
        for d in b.list():
            if displays.remembered(d):
                b.remove(d)
    elif '--selftest' in sys.argv:
        selftest()
    else:
        App().root.mainloop()


if __name__ == '__main__':
    main()
