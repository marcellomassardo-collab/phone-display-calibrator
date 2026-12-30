#!/bin/sh
# .dmg from "dist/Phone Display Calibrator.app" (signed only for this computer: there is no Apple developer account)
set -e
cd "$(dirname "$0")/.."
V=$(python3 -c "import pdc; print(pdc.__version__)"); ARCH=$(uname -m)
rm -rf build/dmg; mkdir -p build/dmg; cp -R "dist/Phone Display Calibrator.app" build/dmg/; ln -s /Applications build/dmg/Applications
codesign --force --deep -s - "build/dmg/Phone Display Calibrator.app"
hdiutil create -volname "Phone Display Calibrator" -srcfolder build/dmg -ov -format UDZO "dist/PhoneDisplayCalibrator-$V-mac-$ARCH.dmg"
