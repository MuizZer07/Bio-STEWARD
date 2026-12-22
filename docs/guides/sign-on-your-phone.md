# Sign on your phone

You are away and an agent needs your signature. It sends you a link in the chat. You read the request on your iPhone,
use Face ID, and paste a code back. The agent goes on with other work in the meantime.

![The agent sends a link, you read the request and use Face ID, the code goes back through the chat and Steward checks it](../assets/phone-signing.svg)

Every signed action works this way: releases, going public, policy changes, spending, waivers, amendments and long runs.
Tested on an iPhone and a Mac (Safari). Other devices may work. A passkey syncs through your keychain, so the key you
make on the phone also signs on your Mac, with your fingerprint. The steps are the same there.

## Once: add your phone

| Step | Where | What |
|---|---|---|
| 1 | Mac | `steward authorize phone add` prints an address. Open it on the phone. |
| 2 | iPhone | Tap **Create my signing key**. Copy the code and note the fingerprint. |
| 3 | Mac | `steward authorize phone add CODE` adds the public key to your allowed signers. |
| 4 | Mac | Prepare and sign that `policy.change`. **Compare the fingerprint** that `authorize sign` prints with the one on the phone. |
| 5 | Mac | Commit, bring it to the policy baseline, and run `steward authorize pin`. |

The key does not count before step 5. It is a passkey: the secret half stays in your keychain, behind Face ID.

## Each time

| Who | What |
|---|---|
| Agent | `steward authorize prepare ...`, then `steward authorize phone link` and sends you the link |
| You | open it, read **What your signature covers**, tap **Sign with passkey**, paste the code in the chat |
| Agent | `steward authorize receive CODE`: verified, and stored as an ordinary signed tag |

The agent's own note stands below the facts, because an agent wrote it and nobody checked it. If you did not expect the
request, close the page. Nothing is signed.

## In VS Code

Each approval card has **Sign with passkey** next to **Sign in terminal**. It shows the request, then:

| Button | What happens |
|---|---|
| **Open signing page** | your browser opens the page with the request; you sign with Face ID, your fingerprint or a security key |
| **Copy link for another device** | you get the same link, for the device that holds your passkey |
| **Paste existing code** | for a request you signed already |

Paste the code into the box. The extension runs `steward authorize receive` and shows what the tool stored, or why it
refused. It passes on only a code made for the request on the card.

## Why the code may pass through the chat
It is a signature, not a password. It fits one request, byte for byte, and a single-use request works once. A changed
request, another request, another key, another web page or a signature without Face ID is refused. A "yes" in the chat
never counts.

## Know the limits
- **The page itself.** Whoever controls the page could show one thing and sign another. It is one file that makes no
  network request, and `steward authorize phone check` compares the live page with the one your version ships. To depend
  on nobody else, host that file (`docs/sign.html`) yourself and set `signing_page` under `[policy]` before step 1. Use
  an address whose whole host you control: a passkey belongs to the host, not to one page on it.
- **The object hash.** The phone cannot open your files. As at the terminal, you trust that the prepared request names
  what the agent says.
- **What travels.** The link holds the request, its summary included, so it is as private as your chat. The page's server
  never receives it.
- **A lost phone.** Remove its line from the allowed signers with a signed `policy.change`, and pin again. Passkeys can
  sync to your other Apple devices.
- **Older Steward versions** accept a phone key but do not check that Face ID was used. Upgrade every machine that
  verifies your signatures before you add one.
