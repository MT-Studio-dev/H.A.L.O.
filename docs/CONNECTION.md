# Connection

How the phone reaches the PC, and what to do when it does not. For the first connection follow the [setup guide](SETUP.md).

- [If the phone does not connect](#if-the-phone-does-not-connect) · [When the .local link is not found](#when-the-local-link-is-not-found) · [Firewall](#firewall)
- [Sleep and closed lids](#sleep-and-closed-lids) · [Other networks](#other-networks) · [Two links for one PC](#two-links-for-one-pc) · [Certificates](#certificates)
- [From outside, with Tailscale](#from-outside-with-tailscale)

## If the phone does not connect

Match what the phone shows. The Windows app adds a hint when it can tell which step failed.

| On the phone | Likely cause | What to do |
| --- | --- | --- |
| The setup QR times out | Network access | Use **Fix firewall…** if shown, and look at other firewall or security apps on the PC. Put both devices on the same network, not guest Wi-Fi. Switch off any VPN on the phone. In Connection, choose your real Ethernet or Wi-Fi adapter, not one named VMware or vEthernet. On Android 17, let Chrome use nearby devices when it asks, or later under **Settings → Apps → Chrome → Permissions → Nearby devices**. |
| The setup QR shows a certificate or privacy warning | Older certificate | Choose **New phone** in the setup window and scan again. |
| The dock QR shows "This site can't be reached" in Chrome, or Safari can't find the server | Address lookup | See [When the .local link is not found](#when-the-local-link-is-not-found). |
| The dock QR shows a certificate or privacy warning | Certificate | Do not bypass it. Each link has its own certificate. Choose **Set up phone**, do both steps, and check the phone's date. For another link than the one on screen, first switch to it with the **Stable phone link** box and **Connect**. |
| The dock works, but the Windows app says that a phone opened it **past a certificate warning** | Certificate | Somebody chose to proceed past the browser's warning. The dock then works, but nothing proves that the phone talks to your PC, and Chrome does not save the page for offline use. Choose **Set up phone** for that link and do both steps. |
| The dock opens and asks for a code | None | Create a **New pairing code** on the PC. |
| The dock opens and says **PC offline** | The PC sleeps, H.A.L.O. is closed, or the lookup fails | Wake the PC. The page reconnects by itself within seconds. If the PC is awake, open another link that the page shows, if you set up this phone for it. Otherwise see [When the .local link is not found](#when-the-local-link-is-not-found). |

**If New pairing code is disabled**, read the status above it. If port 8765 is busy, the message names the program that uses it. An older copy of H.A.L.O. may still run in the system tray: open it there and choose **Stop & quit**.

If a phone could not return, **agent.log** in the data folder lists when H.A.L.O. started, when the PC woke, and when each dock connected and left. **Data folder** in the Windows app opens it.

## When the .local link is not found

- On iPhone, open the address in **Safari**. If it works there but not in Chrome, switch Chrome on under **Settings → Privacy & Security → Local Network**. [Apple requires that permission to look up .local names](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy). On Android 17, allow **Nearby devices** for Chrome.
- Phones find a .local name with multicast DNS. Guest Wi-Fi and some VPNs block it, and **some routers do not pass a phone's question from Wi-Fi to a PC on a cable**. H.A.L.O. therefore repeats its name every ten seconds. That helps iPhones, which remember what they hear. Android phones always ask, so on such a network they need the address link. A router setting named IGMP snooping, multicast filtering or wireless isolation can be the cause.
- To use the address link, clear **Stable phone link**, press **Connect** and set up the phone for the address shown. That link has its own certificate and its own pairing. Reserve the address for this PC in your router's settings, because the link stops working when the address changes.

## Firewall

H.A.L.O. reads the rules of Windows Firewall and shows **Fix firewall…** when they would keep a phone out. Open it and press **Allow phones**. Windows asks for administrator rights and then adds one rule: this copy of **HALO.exe** may receive data, but only from devices in your own local network. It replaces older rules for the same copy. Nothing changes without your click.

**Copy command** gives you the same command, so that you can read it and run it yourself in PowerShell as administrator.

The rule holds for every kind of network, because Windows 11 [calls each new network Public](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows), also the one at home. H.A.L.O. itself only listens on networks that you confirmed with **Connect**.

If you write a rule yourself, or use another firewall, allow **HALO.exe** as a program and not only a port: the dock uses TCP 8765, the setup of a phone TCP 8766, and the .local name UDP 5353. A copy in another folder needs its own rule. Never forward these ports in your router.

## Sleep and closed lids

**A PC that goes to sleep cuts off every phone.** Many Windows 11 laptops do that after five minutes without use. Check **Keep PC awake for the dock** to stop Windows from sleeping by itself while a phone shows the dock. It is off at first. On battery it ends at 30 %, or on a laptop with [Modern Standby](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-powersetrequest) five minutes after the sleep time set in Windows. The screen still turns off. Two minutes after the last phone was locked, left the dock or switched to **Standby**, the PC may sleep again.

**The lid and the power button still put the PC to sleep**, and no app can change that. To keep a laptop running with its lid closed, open **Control Panel → Power Options → Choose what closing the lid does** and select **Do nothing** where you want it. H.A.L.O. offers to open that page when you check the box. Give a closed laptop enough air.

## Other networks

**Remember this connection at startup** saves the adapter and the network. H.A.L.O. then connects by itself, and moves between the networks you confirmed this way. The first time you switch, for example from the cable to Wi-Fi, choose the new adapter and press **Connect** once. After that it moves by itself, and it returns to the network you chose last as soon as that one is back. Pressing **Connect** while the box is clear forgets these networks.

H.A.L.O. never starts on a network that you did not confirm. The one exception is an address link on a network that Windows cannot identify, or one saved by an earlier version. H.A.L.O. recognizes such a link only by adapter and address, so press **Connect** once more to save the network as well.

If it finds none of your networks for half a minute, Windows shows a message, because no phone can connect until then. Click the message to open H.A.L.O. and choose the network you are on.

To let nobody in from the network, choose **This PC only** and press **Connect**. For a single start you can also pass the address. Choose **Stop & quit** first, then run in PowerShell: `& "$env:LOCALAPPDATA\Programs\MT Studio\HALO\HALO.exe" --ip 192.168.1.20 --adapter Ethernet`.

## Two links for one PC

The **.local link** has a name such as `https://halo-1234abcd.local:8765`. It stays the same when the address of the PC changes. The **address link** has the number instead, such as `https://192.168.1.20:8765`.

Both work at the same time once each has been set up. One phone can use the name while another uses the address. The box **Stable phone link** only decides which one the Windows app shows.

Moving a phone to the other link needs the setup once more, with certificate, code and a new icon, because the browser keeps cookies and settings for each link separately. The old pairing stays on the PC. Revoke it once the new one works.

## Certificates

The phone only trusts your PC because you install its certificate. H.A.L.O. makes one for each link, with a key that never leaves the PC. The certificate of the server is valid for one year, and the root key is thrown away after it was used. When it expires, trust the new one and remove the old one from the phone.

**Set up phone** serves only the public certificate, for up to three minutes. If the phone already trusts an earlier certificate of this PC, it comes over HTTPS. For a new phone, choose **New phone**. This download is not encrypted, so compare the name and the SHA-256 value with the PC before you trust it. If you cannot compare them, use **Export certificate** and send the file another way. Never copy the **tls** folder.

More about the steps: [Apple's certificate guide](https://support.apple.com/en-ca/102390), and [installing the page from Chrome](https://support.google.com/chrome/answer/9658361?co=GENIE.Platform%3DAndroid&hl=en).

## From outside, with Tailscale

[Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) gives your PC an HTTPS address that only your own devices reach, and the phone needs no certificate of ours. You need Tailscale on the PC and the phone, and HTTPS enabled in your tailnet. The device's name will appear in public [certificate transparency logs](https://tailscale.com/docs/how-to/set-up-https-certificates), so choose one that says nothing about you. H.A.L.O. never opens a public tunnel. Use **Serve**, not Funnel.

1. On the PC run `tailscale serve --bg --https=8765 http://127.0.0.1:8765` once in PowerShell. Follow Tailscale's instructions for HTTPS if it asks.
2. In H.A.L.O. choose **Tailscale Serve · Managed HTTPS** in Connection, then **Connect**. Enter the address that Serve printed, with the port. H.A.L.O. only accepts requests for exactly this address and listens only inside the PC.
3. Scan the QR of the Windows app, add the page to the Home Screen, open it from there and pair it.

To stop, run `tailscale serve --https=8765 off`. See the [Serve commands](https://tailscale.com/docs/reference/tailscale-cli/serve).

Another private VPN works as well: choose its address in the Windows app and keep others out with its own rules. H.A.L.O. does not set up a VPN.
