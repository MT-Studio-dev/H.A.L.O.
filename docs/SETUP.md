# Set up H.A.L.O. on your PC and phone

You need Windows 11 x64 and a phone on the same home network. Allow about ten minutes for the first phone.

## 1. Start the app

1. Extract the ZIP. Keep the folder somewhere permanent, because Windows Firewall remembers the location of **HALO.exe**.
2. To install it, run **Install.cmd**. To try it first, open **HALO.exe** directly.
3. The app is unsigned, so Windows may show a SmartScreen notice. Compare the ZIP with its published SHA-256 value before continuing.

## 2. Choose your network

1. In **Connection**, select your Ethernet or Wi-Fi adapter. Do not choose one named VMware or vEthernet.
2. Keep **Stable phone link (.local)** checked. Check **Remember this connection at startup** if you want it every time.
3. Press **Connect**. If Windows asks about network access, allow it on your private network.
4. If **Fix firewall…** appears, open it and follow the steps.

## 3. Trust the certificate, once per phone

1. Press **Set up phone** and scan the QR.
2. Compare the name and SHA-256 fingerprint on the phone with the ones on the PC. Stop if they differ.
3. **iPhone:** install the profile in Settings. Then turn on trust for it under **General → About → Certificate Trust Settings**.
4. **Android:** install the file as a CA certificate in the security settings.

## 4. Pair

1. Close the setup window and scan the QR in the main window.
2. Add the page to the Home Screen and open it from there.
3. On the PC, choose what this phone may do and press **New pairing code**. Enter the eight digits on the phone.

Start with **PC controls & apps** only. You can change access later with **Edit permissions**.

| Permission | What the phone can do |
| --- | --- |
| Always included | See PC readings, sound levels and media titles |
| PC controls & apps | Change volume, brightness and audio output, control playback, open approved apps, lock the PC |
| Sleep, restart & off | Use the power actions, after confirming each one |
| Files, clipboard & screenshots | Take a screenshot, read or set the clipboard, send and receive files |
| Connected services | See weather, services, calendar and sensors. Use OBS, MQTT, Home Assistant and Wake-on-LAN actions |

## If the phone does not connect

The Windows app names the step that failed. The [README](../README.md#if-the-phone-does-not-connect) explains each one.

## Update or remove

- **Update:** choose **Stop & quit**, then run the new **Install.cmd**. Pairings and settings are kept.
- **Remove:** choose **Stop & quit**, then run **Uninstall.cmd**. Remove the H.A.L.O. certificate from your phone, and its rule from Windows Firewall if you added one. Your settings stay in `%LOCALAPPDATA%\MT Studio\HALO` until you delete them.
