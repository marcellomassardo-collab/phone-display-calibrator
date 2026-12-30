# pyinstaller packaging/pdc.spec
import os
import sys
root = os.path.dirname(SPECPATH)
sys.path.insert(0, root)
from pdc import APP_NAME, __version__
a = Analysis([os.path.join(root, 'run.py')], pathex=[root], datas=[(os.path.join(root, 'pdc', 'data'), 'pdc/data')],
             hiddenimports=['pdc.windows', 'pdc.dxgi', 'pdc.mac', 'pdc.linux'], excludes=['PIL', 'matplotlib', 'scipy', 'pytest', 'IPython'])
a.binaries = [b for b in a.binaries if 'videoio_ffmpeg' not in b[0]]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name='PhoneDisplayCalibrator', console=False,
          icon=os.path.join(SPECPATH, 'icon.icns' if sys.platform == 'darwin' else 'icon.ico'))
coll = COLLECT(exe, a.binaries, a.datas, name='PhoneDisplayCalibrator')
if sys.platform == 'darwin':
    app = BUNDLE(coll, name=APP_NAME + '.app', icon=os.path.join(SPECPATH, 'icon.icns'), bundle_identifier='io.github.phonedisplaycalibrator',
                 version=__version__, info_plist={'NSHighResolutionCapable': True, 'LSMinimumSystemVersion': '12.0'})
