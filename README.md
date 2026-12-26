# 🎄👹 Inbox Krampus 👹🎄

Built for **Fly.io Hack-mas 2026** (Dec 26 – Jan 1), aiming squarely at the
**Ugliest Sweater Award** with a side of the **Box partner prize**.

Inbox Krampus is a Christmas demon agent in a gloriously tacky sweater who
lives on a **Fly.io Sprite** and judges spam. Feed him an inbox (seed samples
or paste your own mail — no real mailbox is ever touched) and he sorts every
sender onto the **Naughty** or **Nice** list. Naughty senders get lumps of
coal 🪨, nice senders get candy canes 🍬, and the full battle report is
filed to **Box** through the **Sprites Box connector** — the Box credential
never enters the Sprite; calls go through the Sprites gateway
(`upload/files/content`, attributes before file).

The interface is deliberately hideous: blinking Christmas lights, falling
snow, a repeating ugly-sweater stripe background, Comic Sans, dashed gold
borders. It is, we believe, the most gloriously tacky agent of Hack-mas.

## Run it

```sh
BOX_GATEWAY_URL="http://sprite.internal/v1/gateway/box/<connection_id>" \
PORT=8080 python3 krampus.py
```

Without `BOX_GATEWAY_URL` the battle report is saved to `./reports/` instead,
so the demo works anywhere. Pure Python 3 standard library, zero deps.

## How it judges

Weighted signal scoring over sender/subject/body: fake prizes, phishing,
wire-transfer asks, screaming sales spam and exclamation abuse push a sender
Naughty; receipts, calendar reminders, release notes and family mail keep
them Nice. Every verdict lists Krampus's reasons.
