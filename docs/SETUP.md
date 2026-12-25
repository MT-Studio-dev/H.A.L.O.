# Set up H.A.L.O. on your PC and phone

You need Windows 11 x64 and a phone on the same home network. Allow about ten minutes for the first phone.

## 1. Start the app

1. Extract the ZIP. Keep the folder somewhere permanent, because Windows Firewall remembers the location of **HALO.exe**.
2. To install it, run **Install.cmd**. To try it first, open **HALO.exe** directly.
3. The app is unsigned, so Windows may show a SmartScreen notice. Compare the ZIP with its published SHA-256 value before continuing.

## 2. Choose your network

1. In **Connection**, select your Ethernet or Wi-Fi adapter. Do not choose one named VMware or vEthernet.
2. Keep **Stable phone link (.local)** checked. Check **Remember this connection at startup**, and answer Y when **Install.cmd** asks about Windows sign-in, so that the link returns after a restart. The first time the PC uses another network, such as Wi-Fi instead of the cable, choose that adapter and press **Connect** once. After that H.A.L.O. moves by itself.
3. Press **Connect**. If Windows asks about network access, allow it on your private network.
4. If **Fix firewall…** appears, open it and follow the steps.
5. A sleeping PC cannot talk to your phone. Check **Keep PC awake for the dock** to prevent that at your desk. Closing the lid still puts a laptop to sleep, unless you change that in Windows. H.A.L.O. shows you where.

## 3. Trust the certificate, once per phone

Press **Set up phone** and scan the QR. If the phone shows a certificate warning, choose **New phone** on the PC and scan again.

**iPhone**

1. Open the link in **Safari**. If the camera opens another browser, copy the address into Safari.
2. In Settings tap **Profile Downloaded** within eight minutes. Open the certificate's details and compare the name and SHA-256 with the PC. Install it only if they match.
3. Turn on trust under **General → About → Certificate Trust Settings**.

**Android**

1. On Android 17, let Chrome use nearby devices when it asks.
2. In Settings search for **CA certificate**, choose **Install anyway** and pick the downloaded file. Do not choose **Wi-Fi certificate**.
3. Open **Trusted credentials → User** and compare the certificate with the PC. Remove it if it differs.

## 4. Pair

1. Close the setup window and scan the QR in the main window. On iPhone, open it in **Safari**.
2. Add the page to the Home Screen and open it from there.
3. On the PC, choose what this phone may do and press **New pairing code**. Enter the eight digits on the phone.

Start with **PC controls & apps** only. You can change access later with **Edit permissions**.

| Permission | What the phone can do |
| --- | --- |
| Always included | See PC readings, sound levels and media titles |
| PC controls & apps | Change volume, brightness and audio output, control playback, open approved apps, lock the PC |
| Sleep, restart & off | Use the power actions, after confirming each one |
| Files, clipboard & screenshots | Take a screenshot, read or set the clipboard, send and receive files |
| Connected services | See weather, your other PCs, services, calendar and sensors. Use OBS, MQTT, Home Assistant and Wake-on-LAN actions |

If another display already has its own layout, the phone offers to take it over.

## 5. Add your other PCs (optional)

One phone can show several PCs. On the PC you want to see, choose **Other PCs → New code**. On the PC that your phone uses, choose **Other PCs** and enter the link and the code. Give the phone **Connected services** access with **Edit permissions**. Then tap the profile name at the top right of the dock and choose **PCs**. The [README](../README.md#several-pcs-on-one-dock) has the details.

## If the phone does not connect

If the phone cannot find the server, clear **Stable phone link**, press **Connect** and repeat steps 3 and 4 for the address shown. Some home routers need this for Android phones when the PC is on a cable. Phones that already use the .local link keep it.

The [README](../README.md#if-the-phone-does-not-connect) explains every other message.

## Update or remove

- **Update:** choose **Stop & quit**, then run the new **Install.cmd**. Pairings and settings are kept.
- **Remove:** choose **Stop & quit**, then run **Uninstall.cmd**. Remove the H.A.L.O. certificate from your phone, and its rule from Windows Firewall if you added one. Your settings stay in `%LOCALAPPDATA%\MT Studio\HALO` until you delete them.
