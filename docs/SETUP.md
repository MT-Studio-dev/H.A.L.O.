# Set up H.A.L.O.

About ten minutes for the first phone, three for the next one.

You need

- a PC with 64-bit Windows 11, or Windows 10 version 1809 or newer,
- an iPhone with iOS 16.4 or newer, or a phone with Android 10 or newer and Chrome,
- both in the same home network. A guest Wi-Fi keeps devices apart,
- administrator rights on the PC, once, so that Windows Firewall lets your phone in. Without them, H.A.L.O. only works on the PC itself.

[1. Install](#1-install-it-on-the-pc) · [2. Connect the PC](#2-connect-the-pc-to-your-network) · [3. Check the phone](#3-check-that-your-phone-finds-the-pc) · [4. Certificate](#4-install-the-certificate-once-per-phone) · [5. Pair](#5-pair-your-phone) · [6. On your desk](#6-on-your-desk) · [Update](#update) · [Remove everything](#remove-everything)

## 1. Install it on the PC

1. Download the file that starts with **HALO-Setup** from the [newest release](https://github.com/MT-Studio-dev/H.A.L.O./releases/latest) and open it.
2. H.A.L.O. is not signed yet, so Windows warns you. In Edge, choose **⋯ → Keep → Show more → Keep anyway**. When Windows says that it protected your PC, choose **More info → Run anyway**.
3. Leave **Start H.A.L.O. when I sign in to Windows** ticked, so that your phone finds the PC after a restart. Press **Install**, then **Finish** to open H.A.L.O.

**Before you open the file**, you can make sure that it is the original. Compare its SHA-256 with the one that the release page shows next to it:

```powershell
Get-FileHash "$HOME\Downloads\HALO-Setup-*.exe"
```

**If Smart App Control blocks the file**, there is no button to go on. Windows makes no exception for a single program, so H.A.L.O. cannot run on that PC for now.

## 2. Connect the PC to your network

<img src="images/windows.png" width="420" align="right" alt="H.A.L.O. on Windows: the network and the Connect button at the top, below them the pairing code and the QR code of the dock">

1. H.A.L.O. suggests your Wi-Fi or Ethernet. Press **Connect** and confirm.
2. If Windows asks whether H.A.L.O. may use the network, choose **Allow** and leave the ticks as they are. The question can hide behind other windows.
3. If **Fix firewall…** appears, open it, press **Allow phones** and answer **Yes**. This adds one rule to Windows Firewall. It lets only H.A.L.O. receive data, and only from devices in your own network.

Choose another entry only if you know that the suggested one is wrong. Entries named VMware, VirtualBox, vEthernet or like a VPN usually do not lead to your phone.

H.A.L.O. keeps running when you close its window. You find it next to the clock, as a ring. Windows 11 may hide it behind the **^** arrow there. **Stop & quit** ends it.

<br clear="right">

## 3. Check that your phone finds the PC

Scan the QR code in the H.A.L.O. window with your phone. Open it in **Safari** on an iPhone and in **Chrome** on Android. On Android 17, let Chrome use nearby devices when it asks.

| Your phone shows | What it means | What to do |
| --- | --- | --- |
| A warning about the certificate or the connection | The phone found the PC. That is all we want to know now. | Close the page and go on with step 4. |
| The server or site cannot be found | The phone does not find the PC by its name. That is normal with Android 11 or older, and with some routers when the PC is on a cable. | On the PC, clear **Stable phone link**, press **Connect** and scan the new QR code. |
| Nothing for a long time | Something in between blocks the way. | Use the same Wi-Fi, not a guest network. Switch off a VPN on the phone and on the PC. Look at other security programs on the PC. [More causes](CONNECTION.md#if-the-phone-does-not-connect) |

## 4. Install the certificate, once per phone

The certificate lets your phone recognize your PC, so that nobody else in the network can pretend to be it. It is made on your PC and is only valid for this one link. H.A.L.O. throws away the key that could sign further certificates right after using it.

On the PC, press **Set up phone**. Scan the QR code there and compare the name and the SHA-256 with what your phone shows before you trust it.

**iPhone**

1. Open the link in **Safari** and allow the download. If the camera opens another browser, copy the address into Safari.
2. Open Settings, tap **Profile Downloaded** within eight minutes and install it. Its name ends with the one on your PC, for example halo-1234abcd.local.
3. Go to **General → About → Certificate Trust Settings** and switch it on.

**Android**

1. Let Chrome download the file.
2. In Settings, search for **CA certificate**, choose **Install anyway** and pick the file. Do not choose **Wi-Fi certificate**.
3. To compare it, open **Trusted credentials → User**, on Samsung phones **View security certificates → User**. Remove it if it differs.

Android now says that the network may be monitored. It says that about every certificate you add yourself.

## 5. Pair your phone

1. Close the setup window on the PC and scan the QR code in the main window again. The dock opens without a warning.
2. On an iPhone, tap **Share → Add to Home Screen**, leave **Open as Web App** on, and open H.A.L.O. from there **before** you enter the code, because the icon has its own pairing. Since iOS 26, **Share** is behind the button next to the address. On Android, open the menu of Chrome and choose **Install and create shortcut → Install**. Older versions call it **Add to Home screen**.
3. On the PC, tick what this phone may do. Weather, calendar and your other PCs belong to **Connected services**. [What each box allows](../SECURITY.md#device-access)
4. Press **New pairing code** and enter the eight digits on the phone within three minutes.

If you already have a dock with its own layout, the phone offers to take it over.

## 6. On your desk

- **The dock says PC offline after a few minutes?** Your PC went to sleep. Many Windows 11 laptops do that after five minutes without use. Tick **Keep PC awake for the dock** in H.A.L.O. on the PC. Closing the lid still puts a laptop to sleep, [unless you change that](CONNECTION.md#sleep-and-closed-lids).
- **The screen of an iPhone goes dark?** H.A.L.O. keeps it on, but from the Home Screen that needs iOS 18.4. On an older one, set **Auto-Lock** to **Never** in the iPhone's own settings.
- **Weather:** tap **Tools → Weather** and choose your city.
- **CPU temperature and fans:** Windows does not know them. [A free program adds them](INTEGRATIONS.md#temperatures-fans-and-frame-rate).

The [guide](GUIDE.md) explains the pages, and how [one phone shows several PCs](GUIDE.md#several-pcs-on-one-dock).

## Update

Open the newer installer. It closes H.A.L.O., replaces the program and keeps phones, certificates, settings and your choices.

**If you used 0.2.0 without installing it:** choose **Stop & quit** there and install the new version. Tick **Remember this connection at startup** and press **Connect** once more. Your phones stay paired. Windows may ask about the network again, because the program is in a new place. On each phone, close H.A.L.O. completely and open it again, because an open dock still shows the old version. Then delete the old folder.

## Remove everything

1. **On the PC:** Windows **Settings → Apps → Installed apps → H.A.L.O. → Uninstall**. It asks whether your settings and paired phones should go too. Files that phones sent to this PC stay in `%LOCALAPPDATA%\MT Studio\HALO\Inbox`.
2. **Windows Firewall:** search the Start menu for **Allow an app through Windows Firewall**, press **Change settings**, select **H.A.L.O.** and choose **Remove**. This needs administrator rights.
3. **iPhone:** open **Settings → General → VPN & Device Management**, tap the profile and remove it. Then delete the icon.
4. **Android:** search Settings for **Trusted credentials**, on Samsung phones **View security certificates**, open **User**, tap the certificate and remove it. Then delete the data of this site in Chrome, and the icon.
5. If you used Tailscale Serve, run `tailscale serve --https=8765 off`.
