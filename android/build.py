"""Builds the phone app with the Android SDK command line tools only (no Gradle).
Signing: PDC_KEYSTORE and PDC_KEYPASS; without them the usual debug key is used."""
import glob
import os
import shutil
import subprocess
import sys
import zipfile

os.chdir(os.path.dirname(os.path.abspath(__file__)))
win = os.name == 'nt'
sdk = os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT') or os.path.expanduser('~/AppData/Local/Android/Sdk' if win else '~/Android/Sdk')
newest = lambda p: sorted(glob.glob(os.path.join(sdk, p)), key=lambda x: [int(''.join(c for c in n if c.isdigit()) or 0) for n in os.path.basename(x).replace('android-', '').split('.')])[-1]
tools, jar = newest('build-tools/*'), os.path.join(newest('platforms/android-*'), 'android.jar')
tool = lambda n, bat=False: os.path.join(tools, n + (('.bat' if bat else '.exe') if win else ''))


def run(*a):
    r = subprocess.run(a, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'{a[0]} failed\n{r.stdout}{r.stderr}')


shutil.rmtree('out', ignore_errors=True)
os.makedirs('out/classes')
run(tool('aapt2'), 'compile', '--dir', 'res', '-o', 'out/res.zip')
run(tool('aapt2'), 'link', '-o', 'out/a.apk', '-I', jar, '--manifest', 'AndroidManifest.xml', '--java', 'out/gen', 'out/res.zip')
run('javac', '-nowarn', '--release', '11', '-encoding', 'UTF-8', '-cp', jar, '-d', 'out/classes', *glob.glob('src/**/*.java', recursive=True), *glob.glob('out/gen/**/*.java', recursive=True))
with zipfile.ZipFile('out/classes.jar', 'w') as z:
    for f in glob.glob('out/classes/**/*.class', recursive=True):
        z.write(f, os.path.relpath(f, 'out/classes'))
run(tool('d8', True), '--release', '--min-api', '30', '--lib', jar, '--output', 'out', 'out/classes.jar')
with zipfile.ZipFile('out/a.apk', 'a', zipfile.ZIP_DEFLATED) as z:
    z.write('out/classes.dex', 'classes.dex')
run(tool('zipalign'), '-f', '4', 'out/a.apk', 'out/b.apk')
key, word = os.environ.get('PDC_KEYSTORE') or os.path.expanduser('~/.android/debug.keystore'), os.environ.get('PDC_KEYPASS') or 'android'
os.makedirs('../pdc/data', exist_ok=True)
env_word = dict(os.environ, PDC_W=word)
r = subprocess.run([tool('apksigner', True), 'sign', '--v4-signing-enabled', 'false', '--ks', key, '--ks-pass', 'env:PDC_W', '--out', '../pdc/data/phone-app.apk', 'out/b.apk'], env=env_word, capture_output=True, text=True)
if r.returncode:
    sys.exit(r.stderr)
print('phone-app.apk', os.path.getsize('../pdc/data/phone-app.apk'))
