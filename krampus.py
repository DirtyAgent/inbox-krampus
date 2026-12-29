#!/usr/bin/env python3
"""Inbox Krampus — a gloriously tacky Christmas demon agent that judges spam.

Runs on a Fly.io Sprite. Judges seed/pasted mail into Naughty/Nice lists,
hands out coal, and files the battle report to Box through the Sprites
Box connector gateway (key never touches the Sprite). No real mailbox.
"""
import html
import json
import os
import re
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

PORT = int(os.environ.get("PORT", "8080"))
# Sprites connector gateway base for Box, e.g.
# http://sprite.internal/v1/gateway/box/<connection_id>   (Sprites 2)
# https://api.sprites.dev/v1/gateway/box/<connection_id> (Sprites 1)
BOX_GATEWAY = os.environ.get("BOX_GATEWAY_URL", "").rstrip("/")
REPORT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")

SEED_MAIL = [
    {"from": "winner@totally-legit-prizes.example", "subject": "YOU WON $1,000,000!!! Claim NOW", "body": "Dear winner, send your bank details to claim your prize. Act fast, offer expires in 1 hour!!"},
    {"from": "crypto-king@moon-returns.example", "subject": "GUARANTEED 900% returns, zero risk", "body": "Invest now, double your money overnight. Wire transfer only. Do not tell your bank."},
    {"from": "support@paypa1-secure.example", "subject": "Your account is LOCKED - verify immediately", "body": "We detected suspicious activity. Click here and enter your password and card number to unlock."},
    {"from": "deals@mega-discount-outlet.example", "subject": "FINAL SALE!!! 99% OFF everything!!!", "body": "Buy buy buy. Unsubscribe link is broken, sorry not sorry. You are subscribed forever."},
    {"from": "prince@royal-treasury.example", "subject": "Confidential: help transfer $45 million", "body": "I need a trustworthy partner to receive funds. Send a small processing fee first."},
    {"from": "mom@family.example", "subject": "Christmas dinner at 6, bring the sweater", "body": "Hi sweetie, dinner is at six. Wear the ugly sweater, grandma insists. Love, Mom."},
    {"from": "receipts@bookshop.example", "subject": "Your receipt: The Design of Everyday Things", "body": "Thanks for your order. Your book ships tomorrow. Order total $24.00."},
    {"from": "team@opensource.example", "subject": "v2.0 released - changelog inside", "body": "We shipped the release you asked about. Full changelog and upgrade notes attached."},
    {"from": "pharmacy@cheap-pills.example", "subject": "No prescription needed!!!", "body": "Discount medication shipped discreetly. No questions asked. Pay in gift cards."},
    {"from": "calendar@work.example", "subject": "Reminder: team lunch Friday", "body": "Friendly reminder about Friday lunch. Please RSVP so we can book a table."},
]

NAUGHTY_SIGNALS = [
    (r"you won|winner|prize|claim now", 3, "fake prize bait"),
    (r"guaranteed.*returns|double your money|zero risk|crypto", 3, "investment scam"),
    (r"account is locked|verify immediately|enter your password", 4, "phishing"),
    (r"wire transfer|gift cards|processing fee|bank details", 3, "asks for money/secrets"),
    (r"no prescription|cheap pills", 3, "sketchy pharmacy"),
    (r"99% off|final sale|buy buy buy", 2, "screaming sales spam"),
    (r"act fast|expires in|urgent|immediately", 1, "manufactured urgency"),
    (r"!!!", 1, "exclamation abuse"),
    (r"unsubscribe link is broken|subscribed forever", 2, "no way out"),
    (r"confidential.*million|royal.*treasury|prince", 3, "royalty wire scam"),
]
NICE_SIGNALS = [
    (r"receipt|your order|ships tomorrow", 3, "real receipt"),
    (r"reminder|rsvp|calendar", 2, "calendar reminder"),
    (r"changelog|released|upgrade notes", 2, "release notes you asked for"),
    (r"mom|grandma|dinner|love,", 3, "family"),
]


def judge(mail):
    text = f"{mail.get('from','')} {mail.get('subject','')} {mail.get('body','')}".lower()
    score, reasons = 0, []
    for pat, pts, why in NAUGHTY_SIGNALS:
        if re.search(pat, text):
            score += pts
            reasons.append(why)
    for pat, pts, why in NICE_SIGNALS:
        if re.search(pat, text):
            score -= pts
            reasons.append("nice: " + why)
    verdict = "NAUGHTY" if score >= 3 else "NICE"
    coal = max(0, score) if verdict == "NAUGHTY" else 0
    return {**mail, "score": score, "verdict": verdict, "coal": coal, "reasons": reasons or ["no strong signals"]}


def battle_report(judged):
    naughty = [j for j in judged if j["verdict"] == "NAUGHTY"]
    nice = [j for j in judged if j["verdict"] == "NICE"]
    lines = [
        "🎄 INBOX KRAMPUS BATTLE REPORT 🎄",
        f"Generated: {time.strftime('%Y-%m-%d %H:%M:%S %Z')}",
        f"Judged: {len(judged)}  Naughty: {len(naughty)}  Nice: {len(nice)}  Coal handed out: {sum(j['coal'] for j in naughty)} lumps",
        "",
        "== NAUGHTY LIST (coal for you) ==",
    ]
    for j in sorted(naughty, key=lambda x: -x["score"]):
        lines.append(f"🪨 x{j['coal']}  {j['from']} — {j['subject']}  [{', '.join(j['reasons'])}]")
    lines += ["", "== NICE LIST (candy canes) =="]
    for j in nice:
        lines.append(f"🍬  {j['from']} — {j['subject']}  [{', '.join(j['reasons'])}]")
    lines += ["", "Krampus has spoken. Merry Hack-mas. 🎅"]
    return "\n".join(lines)


def file_report_to_box(report_text):
    """Upload via the Sprites Box connector gateway. Returns status string."""
    name = f"krampus-battle-report-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    if not BOX_GATEWAY:
        os.makedirs(REPORT_DIR, exist_ok=True)
        path = os.path.join(REPORT_DIR, name)
        with open(path, "w") as f:
            f.write(report_text)
        return f"Box gateway not configured yet — report saved locally as {name}"
    boundary = "krampus" + uuid.uuid4().hex
    attrs = json.dumps({"name": name, "parent": {"id": "0"}})
    body = b""
    # attributes MUST come before file (Box gateway quirk)
    body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"attributes\"\r\n\r\n{attrs}\r\n".encode()
    body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\nContent-Type: text/plain\r\n\r\n".encode()
    body += report_text.encode() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        f"{BOX_GATEWAY}/upload/files/content", data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
        entry = (data.get("entries") or [{}])[0]
        return f"Filed to Box via Sprites connector: {entry.get('name', name)} (id {entry.get('id', '?')})"
    except Exception as e:  # keep demo alive, report honestly
        os.makedirs(REPORT_DIR, exist_ok=True)
        with open(os.path.join(REPORT_DIR, name), "w") as f:
            f.write(report_text)
        return f"Box upload failed ({e}); report saved locally as {name}"


PAGE = """<!doctype html><html><head><meta charset=utf-8>
<title>🎄 INBOX KRAMPUS 🎄</title>
<style>
body{{background:repeating-linear-gradient(45deg,#7a0c0c 0 40px,#0c5a1e 40px 80px);color:#fff;
font-family:"Comic Sans MS","Chalkboard SE",cursive;text-align:center;margin:0;padding:20px}}
.lights span{{display:inline-block;width:18px;height:18px;border-radius:50%;margin:4px;animation:blink .5s infinite alternate}}
@keyframes blink{{from{{opacity:.2}}to{{opacity:1;box-shadow:0 0 18px #fff}}}}
.snow{{position:fixed;top:-10px;color:#fff;animation:fall linear infinite;pointer-events:none}}
@keyframes fall{{to{{transform:translateY(110vh) rotate(360deg)}}}}
h1{{font-size:56px;text-shadow:4px 4px #000, -2px -2px #ff0;letter-spacing:2px}}
.sweater{{background:repeating-linear-gradient(0deg,#b3001b 0 18px,#fff 18px 24px,#0c5a1e 24px 42px,#ffd700 42px 48px);
border:6px dashed #ffd700;border-radius:24px;padding:18px;margin:18px auto;max-width:900px;color:#111}}
table{{margin:auto;background:#fffbe6;color:#111;border:5px ridge #b3001b;border-collapse:collapse}}
td,th{{border:2px dotted #0c5a1e;padding:8px;text-align:left}}
.naughty{{background:#2b2b2b;color:#ffb3b3}} .nice{{background:#e6ffe6}}
button{{font-family:inherit;font-size:24px;background:#ffd700;border:4px outset #b3001b;border-radius:14px;padding:10px 22px;cursor:pointer}}
textarea{{width:90%;height:90px;font-family:inherit}}
pre{{background:#111;color:#7dff7d;text-align:left;padding:14px;overflow:auto;max-width:900px;margin:auto}}
@keyframes rainbow{{0%{{color:#ff0044}}20%{{color:#ffd700}}40%{{color:#00e676}}60%{{color:#2979ff}}80%{{color:#ff6d00}}100%{{color:#ff0044}}}}
h1{{animation:rainbow 1.2s linear infinite}}
@keyframes wiggle{{0%,100%{{transform:rotate(-2deg)}}50%{{transform:rotate(2deg) scale(1.04)}}}}
.wiggle{{display:inline-block;animation:wiggle .6s ease-in-out infinite}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
.spin{{display:inline-block;animation:spin 3s linear infinite;font-size:34px}}
marquee{{background:#000;color:#7dff7d;font-size:20px;border:3px groove #ffd700;padding:6px}}
.ascii{{background:transparent;color:#ffe082;text-align:center;font-family:monospace;font-size:15px;line-height:1.15}}
.counter{{background:#000;color:#0f0;font-family:monospace;border:3px inset #888;display:inline-block;padding:4px 14px;letter-spacing:4px}}
.badge{{background:#ff0044;color:#fff;border:3px dashed #fff;border-radius:50%;padding:10px;font-weight:bold;animation:blink .4s infinite alternate}}
.sparkle{{position:fixed;pointer-events:none;animation:fall 1s linear forwards;z-index:9}}
</style></head><body>
<div class=lights>{lights}</div>
<marquee scrollamount=9>🎄 WELCOME TO KRAMPUS'S HOME PAGE 🎄 BEST VIEWED AT 800x600 IN NETSCAPE NAVIGATOR 🎄 SIGN MY GUESTBOOK 🎄 NO SPAMMERS WERE HARMED (THEY GOT COAL) 🎄</marquee>
<h1><span class=spin>⭐</span> <span class=wiggle>👹</span> INBOX KRAMPUS <span class=wiggle>👹</span> <span class=spin>⭐</span></h1>
<pre class=ascii>
   \\\\  /   KRAMPUS SEES YOUR INBOX   \\  /
    \\\\/     KRAMPUS KNOWS WHO'S NAUGHTY \\/
   (o o)   ~~~ coal for the spammers ~~~
  &lt;|###|&gt;  candy canes for the nice
   /   \\\\   MERRY HACK-MAS, FILTHY SPAMMER
</pre>
<p><span class=badge>NEW!</span> You are visitor <span class=counter>000666</span> <span class=badge>HOT!</span></p>
<p style="font-size:22px">The Christmas demon in the ugliest sweater on the internet.<br>
He judges your spam. Naughty senders get COAL. 🪨 Nice senders get candy canes. 🍬</p>
<div class=sweater>
<form method=post action=/judge>
<button type=submit>👹 JUDGE THE SEED INBOX 👹</button>
<p>…or paste mail below (one per line: <i>from | subject | body</i>) and Krampus judges that instead:</p>
<textarea name=pasted placeholder="scammer@evil.example | YOU WON!!! | send bank details now"></textarea><br>
<button type=submit>🪨 JUDGE MY PASTED MAIL 🪨</button>
</form></div>
{results}
<div class=lights>{lights}</div>
<p>🚧 UNDER CONSTRUCTION SINCE 1997 🚧 · 📖 <u>Sign the guestbook</u> · 📧 <u>Email the Krampus</u> · 🏆 Winner: Ugliest Sweater (self-awarded)<br>
<small>Runs on a Fly.io Sprite · battle reports filed to Box via the Sprites connector · no real mailbox was read</small></p>
<script>
for(let i=0;i<60;i++){{let s=document.createElement('div');s.className='snow';s.textContent='❄';
s.style.left=Math.random()*100+'vw';s.style.fontSize=(10+Math.random()*22)+'px';
s.style.animationDuration=(4+Math.random()*7)+'s';s.style.animationDelay=(-Math.random()*8)+'s';
document.body.appendChild(s);}}
// jingle-bell arpeggio + coal thud, synthesized (no audio files)
function jingle(){{try{{let ctx=new (window.AudioContext||window.webkitAudioContext)();
[1318,1318,1318,1318,1318,1318,1318,1567,1046,1174,1318].forEach(function(f,i){{
let o=ctx.createOscillator(),g=ctx.createGain();o.type='triangle';o.frequency.value=f;
g.gain.setValueAtTime(.18,ctx.currentTime+i*.16);
g.gain.exponentialRampToValueAtTime(.001,ctx.currentTime+i*.16+.3);
o.connect(g);g.connect(ctx.destination);o.start(ctx.currentTime+i*.16);o.stop(ctx.currentTime+i*.16+.32);}});
let o=ctx.createOscillator(),g=ctx.createGain();o.type='sine';o.frequency.value=70;
g.gain.setValueAtTime(.5,ctx.currentTime+1.9);g.gain.exponentialRampToValueAtTime(.001,ctx.currentTime+2.4);
o.connect(g);g.connect(ctx.destination);o.start(ctx.currentTime+1.9);o.stop(ctx.currentTime+2.45);
}}catch(e){{}}}}
document.querySelectorAll('button').forEach(function(b){{b.addEventListener('click',jingle);}});
// sparkle cursor trail, because taste is dead
document.addEventListener('mousemove',function(e){{let s=document.createElement('div');
s.className='sparkle';s.textContent='✨';s.style.left=e.clientX+'px';s.style.top=e.clientY+'px';
document.body.appendChild(s);setTimeout(function(){{s.remove();}},1000);}});
</script></body></html>"""

LIGHTS = "".join(
    f'<span style="background:{c};animation-delay:{i*0.11}s"></span>'
    for i, c in enumerate(["#ff0044", "#ffd700", "#00e676", "#2979ff", "#ff6d00"] * 6)
)


def render(judged=None, report=None, box_status=None):
    results = ""
    if judged:
        rows = ""
        for j in sorted(judged, key=lambda x: -x["score"]):
            cls = "naughty" if j["verdict"] == "NAUGHTY" else "nice"
            icon = "🪨" * j["coal"] if j["verdict"] == "NAUGHTY" else "🍬"
            rows += (f"<tr class={cls}><td>{j['verdict']}</td><td>{html.escape(j['from'])}</td>"
                     f"<td>{html.escape(j['subject'])}</td><td>{icon}</td>"
                     f"<td>{html.escape(', '.join(j['reasons']))}</td></tr>")
        results = (f"<div class=sweater><h2>⚖️ THE JUDGEMENT ⚖️</h2><table>"
                   f"<tr><th>Verdict</th><th>From</th><th>Subject</th><th>Reward</th><th>Krampus says</th></tr>{rows}</table>"
                   f"<p><b>Box:</b> {html.escape(box_status or '')}</p>"
                   f"<pre>{html.escape(report or '')}</pre></div>")
    return PAGE.format(lights=LIGHTS, results=results)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            body = json.dumps({"ok": True, "box_gateway_configured": bool(BOX_GATEWAY)}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
        else:
            body = render().encode()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode(errors="replace"))
        pasted = (form.get("pasted") or [""])[0].strip()
        if pasted:
            mail = []
            for line in pasted.splitlines():
                parts = [p.strip() for p in line.split("|", 2)]
                if parts and parts[0]:
                    mail.append({"from": parts[0],
                                 "subject": parts[1] if len(parts) > 1 else "",
                                 "body": parts[2] if len(parts) > 2 else ""})
        else:
            mail = SEED_MAIL
        judged = [judge(m) for m in mail]
        report = battle_report(judged)
        box_status = file_report_to_box(report)
        body = render(judged, report, box_status).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"Inbox Krampus listening on :{PORT} (box_gateway={'set' if BOX_GATEWAY else 'unset'})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
