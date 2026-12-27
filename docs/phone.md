# NEXUS on the iPhone

Talk to NYX from anywhere, approve his cards with Face ID, read what he made, and lock the laptop.

## Set it up once, about ten minutes

1. **On the laptop:** install [Tailscale](https://tailscale.com/download) and sign in. It is free for one person. It makes a private network that only your own devices are in.
2. **On the iPhone:** install Tailscale from the App Store and sign in with the same account. Switch it on.
3. **In NEXUS:** Settings, Phone, switch on *NEXUS on my iPhone*. The first time, Tailscale may ask you to allow HTTPS for your network. NEXUS then shows the address where you do that.
4. Press **Show the code**. Scan the picture with the camera of the iPhone and open the page in Safari.
5. In Safari: Share, **Add to Home Screen**. Open NEXUS from there, type the code, and make the key with Face ID.

An iPhone can only run one VPN at a time, so Tailscale and Proton VPN take turns there. On the laptop Proton VPN stays on. If the phone does not reach the laptop, that is the first thing to look at.

## What you can do

- **NYX:** write, or hold the green button and speak. He goes on working when the phone sleeps, and the answer waits for you.
- **Jobs:** everything you asked for, with its result.
- **Files:** what lies on the NEXUS desktop, in its downloads and documents. Read it, load it, or send a file to the laptop.
- **Laptop:** Away mode, sound, open NEXUS, lock NEXUS, lock Windows.

## Two kinds of locked

| | Who can open it |
|---|---|
| **NEXUS** | Your PIN or face at the laptop, or your phone with Face ID |
| **Windows** | Only your PIN or face at the laptop. While it is locked, NYX can talk, read and write files, but use no programs |

**Away mode** is for going out: NEXUS is locked and covers the screen, Windows stays open below it. A click or a key that would leave the lock screen locks Windows. So does a NEXUS that stops or whose window is closed. The laptop stays awake. Close the lid and it sleeps, then nothing can be reached.
This is a good guard against somebody who sits down at the laptop. It is not as strong as a locked Windows. For a place you do not trust, use *Lock Windows*.

## Why it is safe

- Nothing is opened in your router, and the page is not on the open internet. The small server only listens inside the laptop. Tailscale brings it to your own devices, encrypted.
- Pairing works only with the code on the laptop screen, for one phone, for five minutes.
- Coming in needs the key in your phone **and** Face ID **and** a mark that only the paired phone has. NEXUS keeps only the public half of the key.
- Every card needs Face ID again, for exactly that card. *Always allow* does not count for the phone.
- Some things can only be pressed at the laptop: services, administrator reports, switching the Wi-Fi off.
- Five wrong tries close it for an hour. After 15 quiet minutes your face is asked for again.
- Every order from the phone stands in the log, marked with *iPhone*. At the top of NEXUS a mark shows when the phone is connected.

**Phone lost?** Settings, Phone, *Remove*. It is out at once.
