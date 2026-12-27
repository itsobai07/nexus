# NEXUS on the iPhone

Talk to NYX from anywhere in your home Wi-Fi, approve his cards with Face ID, read what he made, and lock the laptop.

## Set it up once, about five minutes

1. **On the laptop:** Settings, Phone, switch on *NEXUS on my iPhone*. If Windows asks about the network, allow it. The iPhone has to be in the same Wi-Fi, with its VPN off.
2. Press **Show the code**, then **First time on this iPhone?** Scan the picture, open it in Safari and press Allow. That loads the certificate of NEXUS.
3. **On the iPhone:** Settings, General, VPN & Device Management, *NEXUS at home*. Compare the SHA-256 under More Details with the one NEXUS shows, then Install.
4. Settings, General, About, **Certificate Trust Settings**: switch *NEXUS at home* on.
5. On the laptop press **Done, show the code**, scan the new picture and open the page in Safari.
6. In Safari: Share, **Add to Home Screen**. Open NEXUS from there, type the code, and make the key with Face ID.

On the laptop Proton VPN can stay on. If the phone does not reach the laptop, first look whether both are in the same Wi-Fi.

## What you can do

- **NYX:** write, or hold the green button and speak. He goes on working when the phone sleeps, and the answer waits for you. With **+** you put a photo or file beside your words: "how much is this bill, and is the sum right?"
- **Live:** the screen of your laptop, and above it what NYX is doing right now. Tap the picture to see it closer. *NYX browser* shows the page he works on, also while NEXUS is locked. With **Touch the laptop** (Face ID, ten minutes) your finger is the mouse: a tap clicks, holding is the right button, and there is a line to type and the most important keys. While Windows is locked there is no picture.
- **Jobs:** everything you asked for, with its result.
- **Files:** what lies on the NEXUS desktop, in its downloads and documents. Read it, save or share it, or send files to the laptop, up to 8 GB each, with their speed shown. Pictures open inside NEXUS: touch one to see it closer, Close brings you back. Ask NYX for a screenshot and it stands in the chat.
- **Slow or warm phone?** Laptop, switch **NYX in 3D** off. Then you see his picture instead.
- **Laptop:** Away mode, sound, brightness, music, the clipboard in both directions, NYX's credit, open NEXUS, lock NEXUS, lock Windows.

## Files from the laptop to the phone

Open **Send** in NEXUS. Your paired iPhone stands there as a device of its own: drag files onto it. They appear on your phone page at once, without an app and without accepting. *Save or share* puts them into Photos or Files. You can also say "send my CV to my phone".

**Big files:** switch on the **Fast lane** in Send and point the camera of the iPhone at the code. The iPhone then talks straight to the laptop, not through the router. That is about twice as fast, and much faster when Windows can use 5 GHz, which most cards only allow when your router is on 5 GHz too. Switch it off afterwards, the iPhone goes back to your Wi-Fi by itself.

## Two kinds of locked

| | Who can open it |
|---|---|
| **NEXUS** | Your PIN or face at the laptop, or your phone with Face ID |
| **Windows** | Only your PIN or face at the laptop. While it is locked, NYX can talk, read and write files, but use no programs |

**Away mode** is for going out: NEXUS is locked and covers the screen, Windows stays open below it. A click or a key that would leave the lock screen locks Windows. So does a NEXUS that stops or whose window is closed. The laptop stays awake. Close the lid and it sleeps, then nothing can be reached.
This is a good guard against somebody who sits down at the laptop. It is not as strong as a locked Windows. For a place you do not trust, use *Lock Windows*.

**The lock of NEXUS holds.** While NEXUS is locked, Alt+Tab, the Windows key and clicks beside it do nothing. If somebody ends NEXUS or gets past it, Windows locks itself. Ctrl+Alt+Del belongs to Windows and always works, so nobody can be shut in: after your Windows PIN you are out. You find the switch in Settings, Login.

## Why it is safe

- No company stands in between, nothing is opened in your router, and the page is not on the open internet. It answers only in the network where you switched it on. In a cafe it is closed.
- The line is encrypted with NEXUS's own certificate. The key that could make more certificates was thrown away at once, so nobody can use it to fake other websites on your iPhone.
- Other people in your Wi-Fi can see that the page is there, but they only get as far as the first screen.
- Pairing works only with the code on the laptop screen, for one phone, for five minutes.
- Coming in needs the key in your phone **and** Face ID **and** a mark that only the paired phone has. NEXUS keeps only the public half of the key.
- Touching the laptop from the phone needs Face ID again and ends after ten minutes.
- Every card needs Face ID again, for exactly that card. *Always allow* does not count for the phone.
- Some things can only be pressed at the laptop: services, administrator reports, switching the Wi-Fi off.
- Five wrong tries close it for an hour. After 15 quiet minutes your face is asked for again.
- Every order from the phone stands in the log, marked with *iPhone*. At the top of NEXUS a mark shows when the phone is connected.

**Phone lost?** Settings, Phone, *Remove*. It is out at once.

**After about two years** the certificate ends. Switch the phone off and on in Settings and do the steps above again. On the iPhone you can delete the old *NEXUS at home* under VPN & Device Management.

## From outside your home

Not yet. The plan is your own WireGuard VPN at home, on a small computer that is always on: the iPhone then behaves as if it were in your Wi-Fi. It needs a public address from your internet provider. Never open a port of the router for NEXUS itself.
