"use strict";
// Sign a Steward request with a passkey. No network request, no library. What is shown is read from the bytes signed.
const FIELDS = ["repo_id", "action", "object", "scope", "budget", "expires", "baseline", "nonce"];
const TAGGER = "Steward phone signing <phone@localhost>";
const enc = new TextEncoder();
const VERBS = {
  "release.publish": ["Publish a release", "This lets a release be published. A published version cannot be taken back."],
  "release.go-public": ["Make the project public", "This lets private work become public. It cannot be taken back."],
  "policy.change": ["Change the signing policy", "This can change who may sign, and which rules apply, from now on."],
  "spend": ["Allow spending", "This lets an agent spend money, up to the budget below."],
  "waive": ["Set a rule aside", "A check that fails will no longer block."],
  "amend": ["Amend a frozen protocol", null],
  "unseal": ["Open sealed data", "Sealed data can be opened for the first time only once."],
  "freeze.confirmatory": ["Freeze a confirmatory protocol", null],
  "freeze.supersede": ["Replace a frozen set", null],
  "freeze.retire": ["Retire a frozen set", "Its protection ends."],
  "pin.retire": ["Retire a pinned component", null],
  "run.approve": ["Start one long run", null],
  "anchor": ["Confirm a record's current state", null],
};

const GRAVE = ["release.publish", "release.go-public", "policy.change", "spend"]; // these also need a tick

const cat = (...parts) => { const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let at = 0; for (const p of parts) { out.set(p, at); at += p.length; } return out; };
const u32 = (n) => new Uint8Array([n >>> 24, (n >>> 16) & 255, (n >>> 8) & 255, n & 255]);
const str = (b) => { const v = typeof b === "string" ? enc.encode(b) : b; return cat(u32(v.length), v); };
const b64 = (b) => btoa(Array.from(b, (c) => String.fromCharCode(c)).join(""));
const b64url = (b) => b64(b).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const unb64url = (t) => { if (!/^[A-Za-z0-9_-]+$/.test(t)) throw new Error("the link is damaged"); return Uint8Array.from(atob(t.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0)); };
const hash = async (name, b) => new Uint8Array(await crypto.subtle.digest(name, b));
const hex = (t) => Uint8Array.from(t.match(/../g), (h) => parseInt(h, 16));
const sealed = async (prefix, b) => prefix + b64url(cat(b, (await hash("SHA-256", b)).slice(0, 4)));

// Characters a person cannot see are shown as codes, so nothing in a request can hide.
// A backslash is doubled, so such a code always stands for one hidden character.
const HIDDEN = /[\p{Cc}\p{Cf}\p{Cs}\p{Co}\p{Cn}\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}\u2800\\]|(?! )\p{Zs}/gu;
const visible = (t) => t.replace(HIDDEN, (c) => c === "\n" ? c : c === "\\" ? "\\\\" : "\\u{" + c.codePointAt(0).toString(16) + "}");

function parse(text) {
  if (/[\r\v\f\x1c-\x1f\x85\u2028\u2029\ufeff]|-----BEGIN/.test(text)) throw new Error("the request is not in the standard form");
  const lines = text.split("\n");
  if (lines.pop() !== "" || lines[0] !== "steward-authorization/1") throw new Error("this is not a Steward request");
  const out = {};
  let i = 1;
  for (; i < lines.length && lines[i] !== "summary: |"; i++) {
    const at = lines[i].indexOf(": "), key = lines[i].slice(0, at);
    if (at < 0 || !FIELDS.includes(key) || key in out) throw new Error("the request has an unexpected line");
    out[key] = lines[i].slice(at + 2);
    if (FIELDS[i - 1] !== key || !out[key] || out[key] !== out[key].trim()) throw new Error("the request is not in the standard form");
  }
  const rest = lines.slice(i + 1);
  if (i >= lines.length || rest.some((l) => !l.startsWith("  "))) throw new Error("the request has an unexpected line");
  out.summary = rest.map((l) => l.slice(2)).join("\n");
  if (!out.summary || out.summary !== out.summary.trim()) throw new Error("the request is not in the standard form");
  if (FIELDS.some((f) => !(f in out)) || !Object.hasOwn(VERBS, out.action) || !/^[0-9a-f]{32}$/.test(out.nonce)
      || !/^([0-9a-f]{40}|[0-9a-f]{64})$/.test(out.baseline) || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(out.expires)) throw new Error("the request is not complete");
  return out;
}

function tagName(f) {
  if (f.action !== "anchor") return "steward/auth/" + f.nonce;
  const s = Object.fromEntries(f.scope.split(/\s+/).filter((p) => p.includes("=")).map((p) => [p.slice(0, p.indexOf("=")), p.slice(p.indexOf("=") + 1)]));
  return "steward/anchor/" + (s.ledger || "x") + "/" + (s.seq || "0");
}

function request(fragment) {
  const raw = unb64url(fragment), payload = raw.slice(4);
  const when = new DataView(raw.buffer).getUint32(0);
  const f = parse(new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(payload));
  const head = `object ${f.baseline}\ntype commit\ntag ${tagName(f)}\ntagger ${TAGGER} ${when} +0000\n\n`;
  return { fields: f, when, message: cat(enc.encode(head), payload) };
}

function rs(der) { // an ECDSA signature: SEQUENCE { INTEGER r, INTEGER s } -> 32 + 32 bytes
  let at = 2;
  const int = () => { const n = der[at + 1], v = der.slice(at + 2, at + 2 + n); at += 2 + n; const t = v.length > 32 ? v.slice(v.length - 32) : v; return cat(new Uint8Array(32 - t.length), t); };
  return cat(int(), int());
}

async function sign(req, host, origin) {
  const challenge = cat(enc.encode("SSHSIG"), str("git"), str(""), str("sha512"), str(await hash("SHA-512", req.message)));
  const got = await navigator.credentials.get({ publicKey: { challenge, rpId: host, userVerification: "required", timeout: 120000 } });
  const auth = new Uint8Array(got.response.authenticatorData);
  const client = new TextDecoder().decode(got.response.clientDataJSON);
  const head = `{"type":"webauthn.get","challenge":"${b64url(challenge)}","origin":"${origin}"`;
  if (auth.length !== 37 || !client.startsWith(head)) throw new Error("this browser signs in a form that Steward cannot check. Nothing was approved");
  return sealed("SP1.", cat(hex(req.fields.nonce), u32(req.when), auth.slice(32, 37), rs(new Uint8Array(got.response.signature)), enc.encode(client.slice(head.length))));
}

async function enrol(host) {
  const user = { id: crypto.getRandomValues(new Uint8Array(16)), name: "Steward signing", displayName: "Steward signing" };
  const made = await navigator.credentials.create({ publicKey: {
    challenge: crypto.getRandomValues(new Uint8Array(32)), rp: { id: host, name: "Steward signing" }, user,
    pubKeyCredParams: [{ type: "public-key", alg: -7 }], attestation: "none", timeout: 120000,
    authenticatorSelection: { residentKey: "required", requireResidentKey: true, userVerification: "required" } } });
  const point = new Uint8Array(made.response.getPublicKey()).slice(-65);
  const blob = cat(str("sk-ecdsa-sha2-nistp256@openssh.com"), str("nistp256"), str(point), str(host));
  return { code: await sealed("SK1.", cat(point, enc.encode(host))), fingerprint: "SHA256:" + b64(await hash("SHA-256", blob)).replace(/=+$/, "") };
}

// ------------------------------------------------------------------------------------------------ the page
function el(tag, props, ...kids) { const e = Object.assign(document.createElement(tag), props || {}); e.append(...kids.filter((k) => k !== null)); return e; }
const show = (...kids) => { document.getElementById("app").replaceChildren(...kids); scrollTo(0, 0); };
const wrong = (text) => show(el("h1", null, "Nothing to sign"), el("p", { className: "warn" }, text), el("p", null, "Ask for a new link. Nothing was approved."));

function code(title, text, ...more) {
  const box = el("textarea", { readOnly: true, rows: 5, value: text });
  const copy = el("button", { type: "button" }, "Copy the code");
  copy.onclick = async () => { try { await navigator.clipboard.writeText(text); copy.textContent = "Copied"; } catch { box.focus(); box.select(); } };
  show(el("h1", null, title), ...more, copy, box);
}

function until(iso) {
  const minutes = Math.round((Date.parse(iso) - Date.now()) / 60000), day = new Date(iso).toLocaleString();
  return minutes <= 0 ? `expired on ${day}` : `${day} (${minutes < 120 ? minutes + " minutes" : minutes < 2880 ? Math.round(minutes / 60) + " hours" : Math.round(minutes / 1440) + " days"} left)`;
}

function review(req) {
  const f = req.fields, [verb, warning] = VERBS[f.action];
  const row = (name, value) => [el("dt", null, name), el("dd", null, visible(value))];
  const read = el("input", { type: "checkbox" }), mustRead = GRAVE.includes(f.action);
  const go = el("button", { type: "button" }, "Sign with passkey");
  const failed = el("p", { className: "warn", hidden: true });
  const over = () => Date.parse(f.expires) <= Date.now();
  const ready = () => { if (over()) go.textContent = "This request has expired"; go.disabled = over() || (mustRead && !read.checked); };
  read.onchange = ready; ready();
  go.onclick = async () => {
    if (over()) return ready();
    go.disabled = true; failed.hidden = true;
    try {
      const text = await sign(req, location.hostname, location.origin);
      code("Signed. Now paste the code", text,
        el("p", null, "Copy this code and paste it where you started: the chat with your agent, or the box in VS Code. Your computer checks it before anything counts as approved."),
        el("p", { className: "soft" }, `${verb} · ${visible(f.repo_id)} · request ${f.nonce.slice(0, 8)}. The code works once, for this request only.`));
    } catch (e) {
      failed.textContent = e.name === "NotAllowedError" ? "Not signed. It was cancelled, or this device has no signing key." : `Not signed: ${e.message}.`;
      failed.hidden = false; ready();
    }
  };
  show(el("p", { className: "soft" }, `Sign a Steward request · ${location.hostname}`), el("h1", null, verb),
    warning ? el("p", { className: "warn" }, warning) : null,
    el("h2", null, "What your signature covers"),
    el("dl", { className: "card" }, ...row("Project", f.repo_id), ...row("Exact object", f.object), ...(f.scope === "-" ? [] : row("Applies to", f.scope)),
      ...(f.budget !== "none" || f.action === "spend" ? row("Spending limit", f.budget) : []), ...row("Valid until", until(f.expires)), ...row("Request", f.nonce.slice(0, 8))),
    el("details", null, el("summary", null, "Exact details"), el("dl", null, ...row("Action", f.action), ...row("Expires", f.expires), ...row("Policy baseline", f.baseline), ...row("Request number", f.nonce))),
    el("h2", null, "The agent's note"), el("p", { className: "soft" }, "Written by the agent and not checked. If it does not agree with the facts above, do not sign."),
    el("div", { className: "note" }, visible(f.summary) || "(nothing)"),
    mustRead ? el("label", { className: "check" }, read, el("span", null, "I expected this request, and the project and the action are right.")) : null,
    go, failed, el("p", { className: "soft" }, "Not what you expected? Close this page. Nothing is signed."));
}

function setup() {
  const go = el("button", { type: "button" }, "Create my signing key"), failed = el("p", { className: "warn", hidden: true });
  go.onclick = async () => {
    try {
      const made = await enrol(location.hostname);
      code("Key created", made.code, el("p", null, "Paste this code into the chat. It holds the public half of your key, which is not a secret."),
        el("p", null, "Before you sign the change at your computer, check that it shows this fingerprint:"), el("p", { className: "card" }, made.fingerprint));
    } catch (e) { failed.textContent = `No key was created: ${e.message}`; failed.hidden = false; }
  };
  show(el("h1", null, "Sign from this device"), el("p", null, "This makes a passkey for signing Steward requests. The secret half stays in your keychain, behind Face ID, your fingerprint or your passcode."),
    el("p", { className: "soft" }, "You do this once. The key counts only after you approve it at your computer."), go, failed);
}

function start() {
  const hash = location.hash.slice(1).replace(/^s%3[Dd]/, "s="); // an app that opens the link may encode the "="
  if (self !== top) return wrong("This page was opened inside another page.");
  if (!globalThis.PublicKeyCredential || !globalThis.isSecureContext) return wrong("This browser cannot use passkeys here. Open the link in Safari.");
  if (hash === "add") return setup();
  if (!hash.startsWith("s=")) return show(el("h1", null, "Sign a Steward request"), el("p", null, "Open the link that your agent sent you. This page holds no request by itself, and it sends nothing anywhere."));
  let req;
  try { req = request(hash.slice(2)); } catch (e) { return wrong(`The link cannot be read: ${e.message}.`); }
  return review(req);
}
if (typeof document !== "undefined") { addEventListener("hashchange", start); start(); }
