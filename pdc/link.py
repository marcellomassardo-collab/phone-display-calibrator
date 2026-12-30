"""Talks to the phone app over the USB cable."""
import os
import re
import shutil
import socket
import subprocess
import sys
import time

import numpy as np

from .displays import clean_env

PROTOCOL = 1
CFA = {0: (0, 1, 2, 3), 1: (1, 0, 3, 2), 2: (2, 0, 3, 1), 3: (3, 1, 2, 0)}      # where R, G, G, B sit in the 2x2 cell


class LinkError(Exception):
    def __init__(self, code, detail=''):
        super().__init__(f'{code} {detail}'.strip())
        self.code, self.detail = code, detail


PACKAGE = 'pdc.camera'
VERSION = 1                     # versionCode of the bundled phone app
TOOLS = 'https://dl.google.com/android/repository/platform-tools-latest-%s.zip' % {'win32': 'windows', 'darwin': 'darwin'}.get(sys.platform, 'linux')


def find_adb(folder=None):
    exe = 'adb.exe' if os.name == 'nt' else 'adb'
    own = [os.path.join(folder, 'platform-tools', exe)] if folder else []
    places = [shutil.which('adb')] + [os.path.join(os.path.expanduser(p), exe) for p in ('~/AppData/Local/Android/Sdk/platform-tools', '~/Library/Android/sdk/platform-tools', '~/Android/Sdk/platform-tools')] + own
    return next((p for p in places if p and os.path.exists(p)), None)


def fetch_adb(folder):
    """downloads Google's own platform-tools; called only after the user agreed"""
    import io
    import urllib.request
    import zipfile
    with urllib.request.urlopen(TOOLS, timeout=60) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    for n in z.namelist():
        if n.startswith('platform-tools/') and '..' not in n:
            z.extract(n, folder)
    p = find_adb(folder)
    if p and os.name != 'nt':
        os.chmod(p, 0o755)
    return p


class Usb:
    """the adb side: which phone is on the cable, is the app there"""

    def __init__(self, adb):
        self.adb = adb

    def run(self, *a, timeout=60):
        flags = {'creationflags': 0x08000000} if os.name == 'nt' else {}
        try:
            r = subprocess.run([self.adb, *a], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, env=clean_env(), **flags)
            return r.returncode, r.stdout + r.stderr
        except (OSError, subprocess.TimeoutExpired) as e:
            return 1, str(e)

    def phones(self):
        """[(serial, state, name)]; state: device, unauthorized, offline..."""
        out = []
        for line in self.run('devices', '-l', timeout=20)[1].splitlines():
            w = line.split()
            if len(w) >= 2 and w[1] in ('device', 'unauthorized', 'offline', 'authorizing', 'no'):
                out.append((w[0], w[1], next((x[6:].replace('_', ' ') for x in w if x.startswith('model:')), w[0])))
        return out

    def installed(self, serial):
        m = re.search(r'versionCode=(\d+)', self.run('-s', serial, 'shell', 'dumpsys', 'package', PACKAGE)[1])
        return int(m.group(1)) if m else 0

    def prepare(self, serial, apk):
        """installs our app if missing or old, opens it, returns the local port that leads to it"""
        if self.installed(serial) < VERSION:
            code, text = self.run('-s', serial, 'install', '-r', apk, timeout=180)
            if code or 'Success' not in text:
                raise LinkError('install', text.strip().splitlines()[-1] if text.strip() else '')
        self.run('-s', serial, 'shell', 'am', 'start', '-n', PACKAGE + '/.MainActivity')
        code, text = self.run('-s', serial, 'forward', 'tcp:0', 'localabstract:' + PACKAGE)
        if code or not text.strip().isdigit():
            raise LinkError('no_answer', text.strip())
        return int(text)

    def leave(self, serial, port):
        self.run('-s', serial, 'forward', '--remove', f'tcp:{port}')


class Phone:
    def __init__(self, port, wait=60, cancelled=lambda: False):
        """waits while the user unlocks the phone and allows the camera"""
        end, hello = time.time() + wait, []
        while True:
            try:
                self.s = socket.create_connection(('127.0.0.1', port), 8)
                self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self.s.settimeout(30)
                self.f = self.s.makefile('rb')
                hello = self._line().split(' ', 2)
                break
            except (OSError, LinkError):
                self.close()
                if time.time() > end or cancelled():
                    raise LinkError('no_answer') from None
                time.sleep(.5)
        if len(hello) != 3 or hello[0] != 'PDC' or hello[1] != str(PROTOCOL):
            self.close()
            raise LinkError('version')
        self.name = ''.join(c for c in hello[2] if c.isprintable())[:60]
        while time.time() < end and not cancelled():
            d = self.ask('info')
            if d.get('ready') == 'true':
                self.limits = int(d['iso0']), int(d['iso1']), float(d['longest'])
                return
            time.sleep(.5)
        self.close()
        raise LinkError('camera')

    def _line(self):
        try:
            b = self.f.readline(2000)
        except OSError as e:
            raise LinkError('lost', str(e)) from None
        if not b:
            raise LinkError('lost')
        return b.decode('utf-8', 'replace').strip()

    def ask(self, command):
        try:
            self.s.sendall((command.replace('\n', ' ') + '\n').encode())
        except OSError as e:
            raise LinkError('lost', str(e)) from None
        r = self._line()
        if not r.startswith('ok'):
            raise LinkError('phone', r)
        return dict(x.split('=', 1) for x in r.split()[1:] if '=' in x)

    def say(self, text):
        self.ask('say ' + text)

    def lock(self):
        self.ask('lock')

    def shoot(self, iso, ns, n=1, area=None, step=1):
        """(linear camera RGB, 0-1, half the RAW resolution; exposure as a relative number)"""
        d = self.ask(f'shoot {int(iso)} {int(ns)} {int(n)} ' + ' '.join(str(int(v)) for v in area or (0, 0, 0, 0)) + f' {step}')
        w, h, white = int(d['w']), int(d['h']), float(d['white'])
        try:
            b = self.f.read(w * h * 2)
        except OSError as e:
            raise LinkError('lost', str(e)) from None
        if len(b) != w * h * 2:
            raise LinkError('lost')
        a = np.frombuffer(b, '<u2').reshape(h, w).astype(np.float32) * (2 ** int(d['shift']) / int(d['n']))
        black = [float(v) for v in d['black'].split(',')]
        q = [(a[i // 2::2, i % 2::2] - black[i]) / (white - black[i]) for i in range(4)]
        r, g, g2, bl = CFA[int(d['cfa'])]
        return np.stack([q[r], (q[g] + q[g2]) / 2, q[bl]], -1), int(d['iso']) * int(d['ns']) * 1e-11

    def close(self):
        for x in ('f', 's'):
            try:
                getattr(self, x).close()
            except (OSError, AttributeError):
                pass
