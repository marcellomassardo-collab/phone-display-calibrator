# Phone Display Calibrator

Corrects the greys of a monitor, TV or projector (shadows too light, bluish or reddish tint, wrong contrast curve) using an Android phone on a USB cable as the light meter. The picture stays 1:1: only the tone curves of red, green and blue change.

1. Install the program and open it. If `adb` is missing it offers to download Google's platform-tools.
2. Connect the phone with **USB debugging** on. The program installs its small camera app on it by itself.
3. Stand the phone still so that it sees the whole display, in the dark, and press Start. About 3 minutes.
4. Look at the before/after table, pick the contrast you like, press Apply. "Back to original" removes everything.

This is still a test release: the complete measurement has been run with one phone (Samsung Galaxy S22) on one display (a 144 Hz laptop, Windows 11, HDR off) and one projector (DLP, Windows 11, HDR on, 60 Hz), where the result was applied with the author's own scripts. On Mac and Linux it has only been tested in parts.

| System | How the correction is applied | State |
|---|---|---|
| Windows 11, HDR on | colour profile (MHC2) | applying and removing tested on a real projector |
| Windows 10/11, SDR | colour profile + graphics card table, again at each login | measured and corrected on a real laptop with a real phone |
| macOS 12+ | colour profile of the display | **experimental**: applying and removing pass on a build machine, not tried on a real monitor yet |
| Linux X11 | XRandR table, again at each login | **experimental**: applying and removing pass on a virtual screen only |
| Linux Wayland | profile given to KDE or to colord (GNOME); SDR only | **experimental**: never tried |

## What it cannot do
A phone is not a colorimeter. It compares greys with the display's own white very well, but it does not know absolute colours: white balance of white itself, saturated colours and nits are left as they are. The phone must give RAW pictures to apps (Camera2 `RAW` + `MANUAL_SENSOR`).

The installers are not signed with paid certificates: Windows SmartScreen and macOS Gatekeeper will warn.

The phone app has no Internet permission and answers only to the computer on the cable. Pictures are never saved.

## Build
`pip install -r requirements.txt pyinstaller`, `pyinstaller packaging/pdc.spec`, then `packaging/windows.nsi` (NSIS), `packaging/mac.sh` or `packaging/linux.sh`. The phone app: `python android/build.py`. Tests: `python -m pytest`.

The phone app started from Google's Camera2Raw sample (Apache 2.0, see `android/LICENSE-Camera2Raw`).

Licence: MIT, except the phone app's camera code, which follows the sample's Apache 2.0.

Written with the help of Claude Code :)
