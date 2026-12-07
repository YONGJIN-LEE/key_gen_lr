# Key Gen LR - Windows desktop app

Standalone Windows calculator for the SDD engineer code, with an optional
(experimental) "read VIN from cable" feature.

## Files
- `sdd_core.py` - the calculation (seed -> password). Verified against the
  reference. VIN is optional; the seed alone produces the password and also
  decodes to the VIN's last 6 digits for verification.
- `j2534.py` - EXPERIMENTAL VIN reader over a J2534 pass-through cable
  (e.g. Mongoose-Plus JLR), standard OBD Mode 09. **Untested on real hardware.**
- `app.py` - tkinter GUI.

## Get the .exe
You don't build it by hand. On every push, GitHub Actions builds
`KeyGenLR.exe` on a Windows runner and attaches it to the **"windows-build"**
release:

    https://github.com/YONGJIN-LEE/key_gen_lr/releases/tag/windows-build

Download `KeyGenLR.exe`, double-click (no install). Windows SmartScreen may warn
about an unknown publisher - choose "More info" -> "Run anyway".

## Build it yourself (on Windows)
    pip install pyinstaller
    cd windows
    pyinstaller --onefile --windowed --name KeyGenLR app.py

## About "Read VIN from cable"
- Windows only, needs the cable's J2534 driver installed.
- Reads VIN via generic OBD (Mode 09). Many newer JLR vehicles with a security
  gateway will not answer, and the cable cannot be shared while SDD holds it.
- If it fails, just type the VIN (or leave it blank - only the seed is needed).
