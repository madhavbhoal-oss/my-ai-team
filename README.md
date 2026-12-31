# My AI team

Four AI teammates in one place: Head of Marketing, Content Manager, Trader and AI Expert. Ask one, or ask the whole team and get one plan.

## Website

**https://madhavbhoal-oss.github.io/my-ai-team/** works once GitHub Pages is turned on for this repository (Settings > Pages > Deploy from a branch > `main`, `/docs`).

Each visitor adds their own free key from [Google AI Studio](https://aistudio.google.com/apikey). The key, chats and business details stay in that visitor's browser. Questions go to Google to be answered. The code is in [`docs`](docs), and changes pushed to `main` go live by themselves.

## Claude version

[My AI team on Claude](https://claude.ai/artifact/PsbmETWjZVh9P9w7BBCDKp) uses the owner's Claude account and needs no key. It is private to the owner. Its code is in [`web-page`](web-page); changing it here doesn't update that page.

## Telegram bot

The code is in [`telegram-bot`](telegram-bot), with [setup steps](telegram-bot/README.md). It needs Python, a free Telegram bot token and a free Google AI key. It replies only while it is running on a computer.

## Keep these private

Never put an AI key or bot token in this repository.

The bot saves your token and key in `telegram-bot/settings.json` and chats in `memory.json`. Git ignores both files. Never upload them by hand.

## Limits

The AI can be wrong. The Trader gives research, not financial advice, and can't place trades.
