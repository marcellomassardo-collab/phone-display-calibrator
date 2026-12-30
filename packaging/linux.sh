#!/bin/sh
# AppImage + .deb from dist/PhoneDisplayCalibrator. Needs appimagetool in PATH and dpkg-deb.
set -e
cd "$(dirname "$0")/.."
V=$(python3 -c "import pdc; print(pdc.__version__)"); ARCH=$(uname -m); DEB=$(dpkg --print-architecture)
desktop() { printf '[Desktop Entry]\nType=Application\nName=Phone Display Calibrator\nComment=Calibrate a display with an Android phone\nComment[it]=Tara lo schermo con un telefono Android\nExec=%s\nIcon=phone-display-calibrator\nCategories=Settings;Graphics;\n' "$1"; }
rm -rf build/AppDir build/deb; mkdir -p build/AppDir/opt build/deb/opt build/deb/DEBIAN build/deb/usr/bin build/deb/usr/share/applications build/deb/usr/share/icons/hicolor/256x256/apps
cp -r dist/PhoneDisplayCalibrator build/AppDir/opt/; cp pdc/data/icon.png build/AppDir/phone-display-calibrator.png
desktop PhoneDisplayCalibrator > build/AppDir/phone-display-calibrator.desktop
printf '#!/bin/sh\nexec "$APPDIR/opt/PhoneDisplayCalibrator/PhoneDisplayCalibrator" "$@"\n' > build/AppDir/AppRun; chmod +x build/AppDir/AppRun
APPIMAGE_EXTRACT_AND_RUN=1 ARCH=$ARCH appimagetool build/AppDir "dist/PhoneDisplayCalibrator-$V-linux-$ARCH.AppImage"
cp -r dist/PhoneDisplayCalibrator build/deb/opt/; ln -s /opt/PhoneDisplayCalibrator/PhoneDisplayCalibrator build/deb/usr/bin/phone-display-calibrator
desktop phone-display-calibrator > build/deb/usr/share/applications/phone-display-calibrator.desktop; cp pdc/data/icon.png build/deb/usr/share/icons/hicolor/256x256/apps/phone-display-calibrator.png
printf 'Package: phone-display-calibrator\nVersion: %s\nArchitecture: %s\nMaintainer: Phone Display Calibrator project <noreply@github.com>\nDepends: libx11-6, libxrandr2, x11-xserver-utils\nRecommends: adb, colord\nDescription: Calibrate a display with an Android phone\n' "$V" "$DEB" > build/deb/DEBIAN/control
dpkg-deb --root-owner-group --build build/deb "dist/PhoneDisplayCalibrator-$V-linux-$DEB.deb"
