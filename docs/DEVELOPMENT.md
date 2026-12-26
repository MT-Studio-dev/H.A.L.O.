# Development

How to build H.A.L.O. yourself, test it and publish a version. If you want to send a change, read [Contribute](../CONTRIBUTING.md) as well.

[How it is made](#how-it-is-made) · [Set up](#set-up) · [Run it](#run-it) · [Tests](#tests) · [Build the installer](#build-the-installer) · [Publish a version](#publish-a-version) · [Check on real phones](#check-on-real-phones)

## How it is made

| Part | Where | What it is |
| --- | --- | --- |
| Program on the PC | `agent/`, started by `run_agent.py` | Python 3.12. A Tkinter window and a FastAPI server in one process, in the session of the signed-in user |
| Page on the phone | `src/`, `public/` | React and TypeScript, built with Vite into `dist/`. The program serves it, so the phone installs nothing |
| Tests | `tests/` | `test_*.py` for the program, `*.spec.ts` for the page in WebKit and Chrome |
| Tools | `tools/` | Packaging, installer, license notices, pictures of the guides |

A few rules hold everywhere. The phone never sends a path, an address or a command, only names that the PC offers. Nothing listens on a network that the user did not confirm. Actions are never repeated after a break.

## Set up

You need 64-bit Windows, Python 3.12, Node.js 24, Git and Google Chrome. In PowerShell:

```powershell
# Name the folder yourself. Windows does not allow a folder name that ends in a dot.
git clone https://github.com/MT-Studio-dev/H.A.L.O. halo
cd halo
py -3.12 -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -m pip install -r requirements.txt -r requirements-dev.txt
npm.cmd ci
npm.cmd run build
```

The commands below use `$python` from here.

## Run it

```powershell
# Keep your tests away from the settings of an installed H.A.L.O.
$env:HALO_DATA = "$PWD\.venv\data"
& $python run_agent.py
```

An installed H.A.L.O. uses the same port, so choose **Stop & quit** there first. After a change in `src`, run `npm.cmd run build` again and reload the page.

- `& $python -m agent.host` runs only the server, without the window, and prints a pairing code.
- `& $python -m tests.demo_host` serves the page at `http://127.0.0.1:18765` with invented data. Its pairing code is `12345678`, and it changes nothing on your PC. Never use it as your normal H.A.L.O.

## Tests

```powershell
& $python -m ruff check agent tests tools run_agent.py
& $python -m ruff format --check agent tests tools run_agent.py
npx.cmd prettier --check src public/sw.js "tests/*.ts"
& $python -m pytest -q

$env:HALO_PYTHON = $python
npx.cmd playwright install webkit
npm.cmd test
```

They take about ten minutes and use their own data. The browser tests start the demo server by themselves and act as an iPhone and an Android phone.

GitHub runs the same tests for every push and pull request. It also builds the installer, then installs, updates and removes H.A.L.O. on a clean PC and keeps pictures of every step.

## Build the installer

You also need [Inno Setup](https://jrsoftware.org/isinfo.php) 6, version 6.7.1 or newer. The script does not look for version 7.

```powershell
# Windows blocks scripts at first. This allows them in this window only.
Set-ExecutionPolicy -Scope Process Bypass -Force
npm.cmd run build
.\tools\package.ps1 -Python $python
.\tools\verify-release.ps1
.\tools\installer\build.ps1
```

| Step | Result |
| --- | --- |
| `package.ps1` | The program folder `release\HALO` with `HALO.exe`, the license and `THIRD-PARTY-NOTICES.txt` |
| `verify-release.ps1` | Compares the folder with the source, starts it once with data of its own and tries pairing, readings and revoking. Port 8765 has to be free |
| `installer\build.ps1` | `release\HALO-Setup-<version>.exe` with its `.sha256` |

All three take `-OutputDir` for another folder than `release`. Never run `tools\installer\test.ps1` on your own PC: it removes H.A.L.O. at the end, and it refuses to start outside of GitHub.

**Licenses.** Packaging lists every part it finds with its license and stops at one that `tools/licenses.py` does not know. Being on that list is no legal advice.

**Your own version of a library.** H.A.L.O. contains four libraries under the GNU LGPL: pystray, recurring-ical-events, x-wr-timezone and zeroconf. To use a changed one, install it into `.venv` in place of the original and run the steps above again. If its version number is different, change it in `requirements.txt` too.

**NVIDIA FrameView.** `package.ps1 -FrameView` adds a small helper that asks an installed NVIDIA FrameView for the CPU temperature, fan speed and frame rate. It needs the x64 C++ build tools of Visual Studio and the FrameView SDK. Keep such a build to yourself: the installer refuses it, because the terms for passing it on are not clear.

## Publish a version

This is for maintainers. Take `0.3.1` as an example.

1. Set the version with `npm.cmd version 0.3.1 --no-git-tag-version` and in `agent/__init__.py`.
2. Describe it in `docs/releases/v0.3.1.md`. Use complete addresses in links, because the text also appears on the release page.
3. Change the version and the links at the top and in the install steps of the [README](../README.md).
4. Commit and tag it, then push **only the tag**: `git push origin v0.3.1`. GitHub tests it, builds the installer and prepares a draft on the [release page](https://github.com/MT-Studio-dev/H.A.L.O./releases) in about 15 minutes.
5. Install the draft on your own PC, read the text and publish it.
6. Push `main` last. The download link in the README then already works.

A version with a hyphen, such as `0.4.0-rc.1`, is for trying out. It becomes a pre-release, and it needs no change in the README. It gets a draft as soon as the notes of its final version exist.

`node tools/pictures.mjs` takes the pictures of the README and the guides again, with invented data and never of your PC. It needs `HALO_PYTHON` as for the tests, and ffmpeg for the moving picture. Names at the end take only some of them, for example `node tools/pictures.mjs hero windows`.

## Check on real phones

Tests cannot show everything. Before a release, try this with one iPhone and one Android phone:

- Turn the phone with the dock open. Nothing may sit below the camera or the gesture bar.
- Change the volume a little and set it back.
- Switch the phone's Wi-Fi off for a moment. The buttons are disabled, and the dock returns by itself.
- Leave the dock open for an evening. The screen stays on and the PC stays awake if you asked for it.
- Let the PC sleep and wake it. The dock returns without a tap.
