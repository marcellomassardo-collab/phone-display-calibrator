"""Manual check with a real or emulated phone: python -m tests.phone_check SERIAL"""
import sys
import time
from pdc import link

usb = link.Usb(link.find_adb())
print('phones', [(s, n) for _, s, n in usb.phones()])
serial = sys.argv[1]
port = usb.prepare(serial, 'pdc/data/phone-app.apk')
f = link.Phone(port)
print(f.name, 'limits', f.limits)
for a in ((200, 1e9 / 60, 1, None, 2), (200, 1e9 / 60, 1, None, 1), (200, 1e9 / 30, 3, (200, 100, 401, 301), 1)):
    x = time.time()
    im, light = f.shoot(*a)
    print(a, im.shape, im.mean((0, 1)).round(4), '%.2f s' % (time.time() - x))
f.say('test àè')
f.lock()
x = time.time()
print('locked', f.shoot(200, 1e9 / 60, 2, (200, 100, 400, 300), 1)[0].shape, '%.2f s' % (time.time() - x))
for bad in ('shoot 1 2', 'shoot 100 10000000 99 0 0 0 0 1', 'what', 'shoot 100 10000000 1 99999 0 10 10 1'):
    try:
        f.ask(bad)
        print('ACCEPTED', bad)
    except link.LinkError as e:
        print('refused', bad, '|', e.detail[:60])
f.close()
f = link.Phone(port)
print('again', f.ask('info')['ready'])
f.close()
usb.leave(serial, port)
