<p align="center">
  <img src="public/icon-192.png" width="84" height="84" alt="H.A.L.O. logo: a ring with a satellite">
</p>

<h1 align="center">H.A.L.O.</h1>

<p align="center">Turn the phone on your desk into a live display and remote control for your Windows PC.</p>

<p align="center">
  <strong><a href="https://github.com/MT-Studio-dev/H.A.L.O./releases/download/v0.3.0/HALO-Setup-0.3.0.exe">Download for Windows</a></strong>
  &nbsp;·&nbsp; <a href="https://github.com/MT-Studio-dev/H.A.L.O./releases/tag/v0.3.0">Release notes &amp; checksum</a>
  &nbsp;·&nbsp; <a href="docs/SETUP.md">Setup guide</a>
</p>

<p align="center">Windows 11 or 10, 64-bit · iPhone or Android · v0.3.0 · Created by <a href="https://github.com/MT-Studio-dev">MT Studio</a></p>

<p align="center">
  <a href="https://github.com/MT-Studio-dev/H.A.L.O./releases/latest"><img src="https://img.shields.io/github/v/release/MT-Studio-dev/H.A.L.O.?label=release&color=1f8f7c" alt="Newest release"></a>
  <a href="https://github.com/MT-Studio-dev/H.A.L.O./actions/workflows/checks.yml"><img src="https://github.com/MT-Studio-dev/H.A.L.O./actions/workflows/checks.yml/badge.svg?branch=main" alt="Automatic checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1f8f7c" alt="MIT license"></a>
</p>

<p align="center">
  <img src="docs/images/hero.png" alt="H.A.L.O. on two phones: clock, weather and PC load in landscape on a stand, and the Monitor page with graph and rings in portrait">
</p>

## A look inside

<div align="center">

| Dock | Monitor | Control |
| :---: | :---: | :---: |
| <a href="docs/images/dock-portrait.png"><img src="docs/images/dock-portrait.png" width="230" alt="Clock, weather, load of CPU, memory, GPU and storage, volume and three buttons"></a> | <a href="docs/images/monitor-portrait.png"><img src="docs/images/monitor-portrait.png" width="230" alt="Readings, a graph of the CPU and rings for CPU, GPU and memory with 58 degrees in the middle"></a> | <a href="docs/images/control-portrait.png"><img src="docs/images/control-portrait.png" width="230" alt="Volume, audio output, brightness and the song that is playing"></a> |

</div>

<p align="center">
  <img src="docs/images/halo.gif" width="640" alt="The dock in motion: numbers count, the rings move with the load and the pages slide">
</p>

<p align="center"><sub>All pictures show an invented PC. <a href="#what-works-on-your-pc">What yours can show</a> depends on its hardware.</sub></p>

## What you can do

- **See how your PC is doing.** Load, clock speed, memory, storage and network, live and for the last six minutes, with temperatures and fans where the PC reports them.
- **Control it without leaving your chair.** Volume, audio output, music, brightness, your favorite programs and macros. Lock the PC with one tap, or put it to sleep or restart it after a confirmation.
- **Keep the day in view.** A clock that you can read from across the room, weather, calendar, reminders and a focus timer.
- **Watch all your PCs at once.** One phone shows the load, temperature and uptime of every PC that runs H.A.L.O.
- **Make it yours.** Five themes, your own wallpaper, separate layouts for wide and upright, and a night schedule.
- **Connect the rest.** OBS, Home Assistant, MQTT and ESP32 sensors, Wake-on-LAN and the health of your own services.

<p align="center">
  <img src="docs/images/themes.png" width="820" alt="The themes Pulse, Daylight, Ember and AMOLED Black">
</p>

## Install or update

1. [Download the installer](https://github.com/MT-Studio-dev/H.A.L.O./releases/download/v0.3.0/HALO-Setup-0.3.0.exe) and open it. It installs for your Windows account, without administrator rights.
2. In H.A.L.O., check that your Wi-Fi or Ethernet is selected and press **Connect**. If **Fix firewall…** appears, open it and choose **Allow phones**.
3. Press **Set up phone** and follow the steps on the screen. The phone has to trust a certificate of your PC once, so that the connection is encrypted.
4. Scan the QR code of the dock, add the page to the Home Screen and enter the pairing code.

The first phone takes about ten minutes. The [setup guide](docs/SETUP.md) shows every step for iPhone and Android.

> [!NOTE]
> The installer is not signed yet, so Windows may say that it protected your PC. Choose **More info → Run anyway**. If **Smart App Control** is on, Windows blocks H.A.L.O. and offers no exception. [More about these warnings](docs/SETUP.md#1-install-it-on-the-pc)

**Update:** open the newer installer. Phones, settings and layouts stay. **Remove:** Windows **Settings → Apps → Installed apps**. [All releases](https://github.com/MT-Studio-dev/H.A.L.O./releases)

## What works on your PC

| Reading | Without any other program | Otherwise |
| --- | --- | --- |
| Load of CPU and threads, clock speed, memory, storage, network, programs, battery | On every PC | |
| Graphics load, and memory of graphics cards | On every PC | |
| Graphics temperature and clock speed | NVIDIA, and most other graphics cards | [LibreHardwareMonitor](docs/INTEGRATIONS.md#temperatures-fans-and-frame-rate) |
| CPU temperature and fans | | [LibreHardwareMonitor](docs/INTEGRATIONS.md#temperatures-fans-and-frame-rate), on most PCs |
| Frame rate in games | | [PresentMon](docs/INTEGRATIONS.md#temperatures-fans-and-frame-rate) |

## Private by design

Your phone talks to your PC directly, inside your own network and encrypted. There is no account, no cloud and no tracking. You decide on the PC what each phone may do, and you can end its access at any time. Only the weather and services that you set up yourself use the internet. [Security and privacy in detail](SECURITY.md)

## Guides

| Guide | What it is about |
| --- | --- |
| [Set up](docs/SETUP.md) | From the download to the first phone, step by step |
| [Use](docs/GUIDE.md) | Dock, monitor, macros, reminders, weather, several PCs |
| [Connection](docs/CONNECTION.md) | When a phone does not connect, firewall, sleep, Tailscale |
| [Sensors and integrations](docs/INTEGRATIONS.md) | Temperatures, frame rate, calendar, OBS, Home Assistant, MQTT |
| [Development](docs/DEVELOPMENT.md) | Build it yourself, tests, releases |

## Build from source

You need 64-bit Windows, Git, Python 3.12 and Node.js 24. In PowerShell:

```powershell
git clone https://github.com/MT-Studio-dev/H.A.L.O. halo
cd halo
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci
npm.cmd run build
.\.venv\Scripts\python.exe run_agent.py
```

[Tests, the installer and how to contribute](docs/DEVELOPMENT.md)

## Help

[Report a bug](https://github.com/MT-Studio-dev/H.A.L.O./issues/new?template=bug_report.yml) · [Suggest an improvement](https://github.com/MT-Studio-dev/H.A.L.O./issues/new?template=feature_request.yml) · [Email MT Studio](mailto:official.mtstudio.dev@gmail.com)

If your phone does not connect, the [connection guide](docs/CONNECTION.md#if-the-phone-does-not-connect) has a table of what it shows and what to do.

## License

H.A.L.O. is free under the [MIT License](LICENSE). It contains software by others that keeps its own licenses, among them four libraries under the GNU LGPL. [THIRD-PARTY-NOTICES.txt](https://github.com/MT-Studio-dev/H.A.L.O./releases/download/v0.3.0/THIRD-PARTY-NOTICES.txt) lists all of it and says where to get the source code. The same file is in the program folder.

Weather comes from [Open-Meteo](https://open-meteo.com/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with air quality from CAMS and place names from [GeoNames](https://www.geonames.org/). This free service is for non-commercial use. In a business, leave the weather location empty.

H.A.L.O. is an independent project. It is not affiliated with, sponsored or approved by any company named here, and it is not related to the Halo games by Microsoft. iPhone and Safari are trademarks of Apple Inc. Android and Chrome are trademarks of Google LLC. Windows and Halo are trademarks of the Microsoft group of companies. QR Code is a registered trademark of DENSO WAVE INCORPORATED. All other names belong to their owners.
