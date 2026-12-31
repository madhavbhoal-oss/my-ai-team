# My AI team

Four AI teammates in one place: Head of Marketing, Content Manager, Trader and AI Expert. Ask one, or ask the whole team and get one plan.

## Web page (easiest)

**[Open My AI team](https://claude.ai/artifact/PsbmETWjZVh9P9w7BBCDKp)** while signed in to Claude. No key or installation is needed.

The code is in [`web-page/index.html`](web-page/index.html). It answers only on claude.ai, because it uses Claude through your account there. Opened from GitHub Pages or your computer, it shows the design but can't reply. Changing the file here doesn't update the live page; ask Claude to update it.

## Telegram bot

The code is in [`telegram-bot`](telegram-bot), with [setup steps](telegram-bot/README.md). It needs Python, a free Telegram bot token and a free Google AI key. It replies only while it is running on a computer.

## Keep these private

The bot saves your token and key in `telegram-bot/settings.json` and chats in `memory.json`. Git ignores both files. Never upload them by hand.

## Limits

The AI can be wrong. The Trader gives research, not financial advice, and can't place trades.
