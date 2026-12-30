# What leaves this PC

The same list stands in NEXUS under **Settings, Privacy**, with what is in use right now.

| To | What | When |
|---|---|---|
| **DeepSeek** (the mind) | Your sentence and the talk before it. Names of your apps and open windows. What you taught NYX and his notes on the subject. The parts of files, pages and pictures he reads for your wish | Each time NYX thinks. Simple orders are done without it |
| **Fish Audio** (the voice) | The words NYX says aloud | When he speaks. Off in Settings, NYX |
| **Websites** | What every browser sends, and what you or NYX type there. Searches go to DuckDuckGo | When a page is opened or something is researched |
| **Public lists and cameras** | Only the question for the list | While Live World is open |
| **Cloudflare** | All that goes between your iPhone and the PC. Cloudflare could read it | Only while "Away from home" is on. It is off until you connect it |
| **NVIDIA** | One picture of a window and your question | Only after you press a card for exactly this |
| **GitHub, Windows app manager** | A project you publish, the name of an app you install | Only after a card |

**Never sent:** the NEXUS PIN, the keys, your voice (it becomes text on the PC), the log.

Before a text goes to the AI, things that look like passwords, keys, codes or card numbers are taken out. That works on patterns, so it can miss one. Do not write secrets to NYX.

# What is kept, and where

Everything lies in `%LOCALAPPDATA%\Nexus05` on this PC. Settings, Privacy shows each part with its size and deletes it.

| Kept | For how long |
|---|---|
| Log of what you said and what NYX did | 60 days, can be switched off |
| What you taught NYX, his notes, what went wrong before | Until you delete it |
| A job that was cut off, with what NYX read for it | Until it is done, at most 3 days |
| Browser of NEXUS: sign-ins, cookies, history | Until you delete it in the browser |
| PIN | Only a slow, salted hash |
| Paired iPhone | Only the public half of its key |
| Keys you typed in at the first start | As a file that your Windows account can read. **Not encrypted** |

The backup in Settings holds settings, notes and the log. Keys, PIN and pairings are never in it.

# Closing it

"Close all ways in" ends the iPhone page, the way from outside and receiving files, all at once. The pairing stays, so you can switch it on again.
