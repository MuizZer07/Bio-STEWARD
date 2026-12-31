# Sign on your phone

You are away and an agent needs your signature. It sends you a link in the chat. You read the request on your iPhone,
use Face ID, and paste a code back. The agent goes on with other work in the meantime.

![The agent sends a link, you read the request and use Face ID, the code goes back through the chat and Steward checks it](../assets/phone-signing.svg)

Every signed action works this way: releases, going public, policy changes, spending, waivers, amendments and long runs.
Tested on an iPhone and a Mac (Safari). Other devices may work. A passkey syncs through your keychain, so the key you
make on the phone also signs on your Mac, with your fingerprint. The steps are the same there.

## You already have a passkey in another project

You need no new one. Steward reads the keys you pinned for your other projects and offers the passkey you have:

```bash
steward authorize phone add --existing               # lists each passkey and the projects that use it
steward authorize phone add --existing FINGERPRINT   # adds the one you name
```

Name one only if you sign with it yourself in a project shown beside it: any program that runs as you can pin a key for a
project of its own. Then follow steps 4 and 5 below. From then on Steward offers the signing link first and the terminal
second, everywhere it asks for your signature.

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

### On the same computer: nothing to copy

Since 1.8.0 the page can bring the signature back by itself.

```mermaid
flowchart LR
  A[Agent: Steward waits<br/>on this computer] --> L[You click the link]
  L --> P[Read, then<br/>Touch ID] --> B[The page goes back<br/>to this computer]
  B --> V[Steward checks it<br/>as always] --> W[Agent goes on]
  classDef a fill:#e8f3ec,stroke:#2f9e66,color:#1d2330;
  class P,V a;
```

| Who | What |
|---|---|
| Agent | `steward authorize phone link --wait`, in the background, and sends you the link it prints |
| You | click it, read, sign with Touch ID, close the page |
| Agent | the command ends with exit code 0 and names what was signed: nothing to paste, nothing to run |

- It waits ten minutes at most (`--minutes`), takes one valid code for this one request, and ends. Waiting costs an agent no tokens.
- Only this computer can reach it (address `127.0.0.1`), and only with the random word in the link. The page adds that address itself; a link
  cannot name another one.
- **Look once more after the passkey.** The signing page shows for a moment what you signed: the action, the project, the object and the request. Not what you read? Tell your agent to stop.
  The page after it comes from the link that the agent wrote: it helps against a mistake, not against an agent that cheats.
- The button sleeps for a moment, and the page stops when its link changes. So a quick change under your finger is stopped. Still, read what stands there when you click.
- Signed on the phone instead? The page copies the code by itself if the browser allows it, and says so. You go back and paste it. If it could not, tap **Copy the code**. Apple devices can share the clipboard, so the code may be on your Mac's clipboard too; it is no secret and works once.
- On the Mac the last page closes its own tab after 3 seconds, if the browser allows it. An iPhone and an iPad did not allow it: there you go back yourself, and the code is copied already. It never closes another tab. A tap, a click, a key or the mouse wheel keeps it open.
- Nobody waits any more? The browser says that it cannot reach the page. Go **Back** or open the link again: the code is there. For that, your browser remembers the code of the last signature; it works once and is no secret. A private window forgets it when you close it.
- Works only when Steward and the browser are on the same computer. On a remote machine use the link without `--wait`.
- Tested with a real passkey in Chrome on a Mac, from click to stored signature. In Safari on a Mac only the way back was tested, with its engine.

The agent's own note stands below the facts, because an agent wrote it and nobody checked it. If you did not expect the
request, close the page. Nothing is signed.

Steward has three signing pages at the same address. `sign.html` has not changed since 1.4.0. `sign-2.html` also knows the actions added
in 1.6.0, and `sign-3.html` the way back to this computer (1.8.0). The same passkey works on all, and `steward authorize phone check` compares them with your version.

## In VS Code

Each approval card has **Sign with passkey** next to **Sign in terminal**. It shows the request, then:

| Button | What happens |
|---|---|
| **Open signing page** | your browser opens the page with the request; you sign with Face ID, your fingerprint or a security key |
| **Copy link for another device** | you get the same link, for the device that holds your passkey |
| **Paste existing code** | for a request you signed already |

**On the same computer with CLI 1.8.0** you paste nothing: after your passkey the page goes back to Steward, and the box in VS Code closes by itself.
In every other case (another device, a remote machine, an older CLI) paste the code into the box. The extension runs `steward authorize receive` and shows what the tool stored, or why it
refused. It passes on only a code made for the request on the card.

## Why the code may pass through the chat
It is a signature, not a password. It fits one request, byte for byte, and a single-use request works once. A changed
request, another request, another key, another web page or a signature without Face ID is refused. A "yes" in the chat
never counts.

## Know the limits
- **The page itself.** Whoever controls the page could show one thing and sign another. It is one file that loads nothing and
  sends nothing over the network (`sign-3.html` can go back to this computer), and `steward authorize phone check` compares the live page with the one your version ships. To depend
  on nobody else, host that file (`docs/sign-3.html`, which can do everything) yourself and set `signing_page` under `[policy]` before step 1. Use
  an address whose whole host you control: a passkey belongs to the host, not to one page on it.
- **The object hash.** The phone cannot open your files. As at the terminal, you trust that the prepared request names
  what the agent says.
- **What travels.** The link holds the request, its summary included, so it is as private as your chat. The page's server
  never receives it. The link and the code stay in your browser's history; a browser that syncs its history takes them along.
- **A lost phone.** Remove its line from the allowed signers with a signed `policy.change`, and pin again. Do this in every
  project that uses it: `phone add --existing` offers a key for as long as any project has it pinned. Passkeys can
  sync to your other Apple devices.
- **Older Steward versions** accept a phone key but do not check that Face ID was used. Upgrade every machine that
  verifies your signatures before you add one.
