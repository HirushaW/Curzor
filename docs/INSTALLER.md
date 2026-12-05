# CURZOR — Packaging and Installer Plan

**Decision proposed:** ship **one self-contained `CurzorSetup.exe`**. The user installs nothing beforehand: no Python, no pip, no internet. Setup contains the app, its Python runtime and libraries, the hand-tracking model, and the Microsoft Visual C++ runtime, which it installs only if the PC doesn't already have a new-enough copy.

**Verified:** 4 December 2026 (sources at the end and in [SOURCES.md](SOURCES.md)). Items marked *confirm in M4* are reasonable but not yet proven on a real Windows machine.

---

## 1. What the user experiences

1. Download or copy `CurzorSetup-<version>.exe` (USB stick is fine, no internet needed).
2. Double-click it. Windows asks once for administrator permission (needed to install into Program Files and, if missing, the Visual C++ runtime).
3. Setup checks for the Visual C++ runtime and installs it silently if needed.
4. Setup installs Curzor into `C:\Program Files\Curzor`, adds a Start-menu entry, and offers a desktop shortcut and "Start Curzor when Windows starts".
5. On first launch Curzor checks the camera (and explains the Windows camera privacy switch if it's off), then runs the 30-second calibration.
6. Uninstall from Settings → Apps removes the program; the user can choose to keep or delete their settings in `%APPDATA%\Curzor`.

**Supported:** Windows 10 and 11, 64-bit (x64). ARM64 Windows is possible later because mediapipe ships a win_arm64 wheel, but it needs a separate build.

---

## 2. What prerequisites does Curzor actually need?

We inspected the Windows wheels of every native dependency on 4 Dec 2026 and listed which Microsoft C/C++ runtime DLLs each one imports and which it already bundles:

| Package (Windows wheel) | Imports VC++ runtime DLLs? | Bundles its own copy? |
|---|---|---|
| mediapipe 1.3.0 (`libmediapipe.dll`, 75 MB) | **No** (runtime statically linked) | — |
| opencv-contrib-python 5.1.0.95 | **No** | — |
| numpy 2.5.5 | Yes: `vcruntime140.dll`, `vcruntime140_1.dll`, a private `msvcp140-<hash>.dll` | Only the private msvcp140 |
| PySide6-Essentials / shiboken6 6.12.1 | Yes: `msvcp140*.dll`, `vcruntime140*.dll`, `concrt140.dll` | **Yes**, all of them |
| CPython 3.12 (python.org build) | Ships `vcruntime140.dll` and `vcruntime140_1.dll` itself | Yes |

**Conclusion:** the PyInstaller bundle will most likely run even without the Visual C++ Redistributable, because the DLLs travel with the app ("app-local"). However, Microsoft's guidance is that the Redistributable is the recommended way, because it "enable[s] automatic updating of the Visual C++ libraries", and that app-local copies are not recommended "for servicing reasons". So Setup **installs the official Redistributable when it's missing or older**, and the app-local copies stay as a fallback. The clean-VM test in M4 proves both paths.

**Not needed:** Python, pip, .NET, DirectX, a GPU driver beyond what Windows already has, or any download at install or run time.

---

## 3. What's inside `CurzorSetup.exe`

| Part | Source | Notes |
|---|---|---|
| Curzor app folder | PyInstaller **one-folder** build (`dist\Curzor\`) | `Curzor.exe` + Python runtime + all libraries |
| Hand model | `models/hand_landmarker.task`, 7,819,105 bytes, SHA-256 `fbc2a300…cde1` | Loaded from a local path only |
| Visual C++ Redistributable (x64) | Microsoft permalink `https://aka.ms/vc14/vc_redist.x64.exe` (Visual Studio 2017–2026, v14) | Downloaded once at **build** time and embedded; never downloaded on the user's PC |
| Licences | `LICENSES\` folder | Apache-2.0 (mediapipe, OpenCV), BSD (numpy), LGPL-3.0 (Qt/PySide6), PSF (Python), PyInstaller bootloader exception, VC++ runtime terms |

Why one-folder rather than one-file: PyInstaller's docs say the one-file exe "is a little slower to start up than the one-folder bundle", because each launch unpacks everything to a temporary `_MEIxxxxxx` folder (left behind if the app crashes or is killed). An installer makes the folder invisible to the user anyway, and the LGPL Qt libraries stay as separate, replaceable files.

---

## 4. Build pipeline (runs on the developer's Windows PC or GitHub Actions)

```text
1. Create venv with Python 3.12, pip install the pinned requirements (RESEARCH.md §10)
2. Verify models/hand_landmarker.task SHA-256
3. PyInstaller (one-folder, no console window):
     pyinstaller --noconfirm --windowed --name Curzor ^
       --collect-all mediapipe ^
       --add-data "models/hand_landmarker.task:models" ^
       curzor/app.py
   (later moved into packaging/curzor.spec)
4. Smoke test dist\Curzor\Curzor.exe --self-test  (loads model, opens camera, exits)
5. Fetch vc_redist.x64.exe from the Microsoft permalink into packaging\redist\
6. Compile the installer: ISCC.exe packaging\installer.iss  → Output\CurzorSetup-<ver>.exe
7. (Release only) code-sign Curzor.exe and CurzorSetup.exe
```

- `--collect-all mediapipe` is needed because pyinstaller-hooks-contrib 2026.10 has a hook for `cv2` but **none for mediapipe**; it collects "all submodules, data files, and binaries" (PyInstaller docs).
- `--add-data SOURCE:DEST` uses a colon, as documented.
- `--windowed` / `--noconsole`: "do not provide a console window".

## 5. Installer (Inno Setup 7.1.1)

- **Version:** Inno Setup **7.1.1** (28 Oct 2026), the version the Inno Setup site calls recommended.
- **64-bit installer:** Inno Setup 7 builds **32-bit installers by default**; set `SetupArchitecture=x64` in `[Setup]`, which also makes `ArchitecturesAllowed` and `ArchitecturesInstallIn64BitMode` default to `x64compatible` (Inno Setup 7.0.0 release notes).
- **Licence:** the Inno Setup site asks commercial users to purchase a licence. Free for this project now; **check before selling Curzor commercially.**

**Visual C++ runtime step (sketch, final code written in M4):**

```pascal
[Files]
Source: "redist\vc_redist.x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Run]
Filename: "{tmp}\vc_redist.x64.exe"; Parameters: "/install /quiet /norestart"; \
  StatusMsg: "Installing Microsoft Visual C++ runtime..."; Check: VCRedistNeeded
```

- `VCRedistNeeded` reads the registry key Microsoft documents, written on its page as `HKEY_LOCAL_MACHINE\SOFTWARE\Wow6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\{x86|x64|arm64}` (the page adds that `Wow6432Node` matters when viewing the x86 package on x64 in Regedit), values `Major`, `Minor`, `Bld`, `Rbld` (DWORD) and `Version` (string), and returns true only if the key is missing or **older** than the bundled package. Microsoft: "you must skip installation of the redistributable package if the currently installed version is more recent."
- Switches `/install /quiet /norestart` are all documented by Microsoft (`/passive` shows a progress bar instead).
- *Confirm in M4:* which registry view (64-bit, or `Wow6432Node`) the x64 package writes on a clean machine; the code will check both. Microsoft's page does not list numeric exit codes, so Setup logs the result and continues if a newer runtime is already present.

## 6. Offline and quality checks before every release

| Check | How |
|---|---|
| Installs and runs with **no network** | Clean Windows 10 and Windows 11 VMs, network adapter disabled |
| VC++ path works | VM **without** the runtime (Setup installs it) and **with** a newer one (Setup skips it) |
| No network traffic at run time | Windows firewall log / Resource Monitor during a 10-minute session. Note: `libmediapipe.dll` imports `WININET.dll`, so we must prove Curzor never triggers a download (we always pass a local model path) |
| Upgrade and uninstall | Install v1 → v1.0.1 over it → uninstall; settings kept/removed as chosen |
| Antivirus / SmartScreen | Scan with Windows Defender; unsigned builds show a SmartScreen "unknown publisher" prompt, solved by code signing before a public release |
| Size and start time | Record installer size, installed size and cold-start time (measured in M0, tracked each release) |

## 7. Sources (read 4 Dec 2026)

- Microsoft Learn, *Latest supported Visual C++ Redistributable downloads*: https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
- Microsoft Learn, *Redistributing Visual C++ files* (switches, registry detection, app-local guidance): https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files
- Inno Setup downloads (7.1.1): https://jrsoftware.org/isdl.php · release notes: https://jrsoftware.org/files/is7-whatsnew.htm
- PyInstaller 6.22.3 docs, operating modes: https://pyinstaller.org/en/stable/operating-mode.html · usage: https://pyinstaller.org/en/stable/usage.html
- Wheel DLL inspection: done locally with `pefile` on the official PyPI Windows wheels listed in §2.

## Code signing (Phase E)

Unsigned builds work but Windows SmartScreen shows "Windows protected your PC / unknown publisher"
until the file earns reputation. Signing needs a certificate the owner chooses (a decision, and a
cost), so CI does not sign yet. Options, checked 2026-12-05:

1. **Microsoft Artifact Signing** (formerly Trusted Signing): cloud signing, no hardware token.
   Basic plan $9.99/month for 5,000 signatures. Eligibility (which countries, individuals or
   organisations only) is decided during identity validation; check it on the
   [pricing page](https://azure.microsoft.com/en-us/pricing/details/artifact-signing/) first.
   Microsoft documents signing from GitHub Actions with an Azure identity stored as repository
   secrets; follow its current setup guide when the account exists.
2. **An OV or EV certificate from a certificate authority**: since 2023 the private key must live on
   a hardware token or a cloud HSM, so signing from GitHub Actions needs the CA's cloud signing
   service.

Either way, sign `Curzor.exe` before Inno Setup packs it, then `CurzorSetup.exe`, with a timestamp
from the provider's timestamp server, and add
`signtool verify /pa` to the Windows CI job.

