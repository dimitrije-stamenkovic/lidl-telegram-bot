# Lidl → Telegram

Svakog jutra proverava lidl.rs i na Telegram kanal šalje **nove** ponude za brendove
PARKSIDE, LIVARNO, SILVERCREST i ERNESTO: sliku, ime, cenu i trajanje ponude.

Prvo pokretanje šalje tekstualni spisak svih aktuelnih ponuda. Posle toga svaka nova ponuda
stiže kao zasebna poruka sa slikom, bez zvuka.

## Podešavanje

1. U Telegramu otvori [@BotFather](https://t.me/BotFather), pošalji `/newbot` i sačuvaj token.
2. Napravi kanal i dodaj bota kao administratora sa pravom slanja poruka.
3. Iz ovog foldera napravi repo i upiši tajne:

   ```bash
   git init -b main && git add . && git commit -m "Lidl Telegram bot"
   gh repo create lidl-telegram-bot --private --source=. --push
   gh secret set TELEGRAM_BOT_TOKEN
   gh secret set TELEGRAM_CHAT_ID    # @ime_kanala, ili -100... za privatan kanal
   gh workflow run lidl.yml          # prvo pokretanje, odmah
   ```

## Izmene

- **Brendovi:** `gh variable set BRANDS --body "PARKSIDE,LIVARNO,SILVERCREST,TRONIC"`
- **Vreme:** `cron` u `.github/workflows/lidl.yml` (UTC)

## Lokalno

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python3 lidl_bot.py --dry-run   # samo ispis, ništa se ne šalje
python3 -m unittest
```

`state.json` pamti poslate ponude. Ako ga obrišeš, sve aktuelne ponude stižu ponovo.
Bot koristi nezvanični API sajta lidl.rs; ako se promeni, workflow će pasti i GitHub šalje mejl.
