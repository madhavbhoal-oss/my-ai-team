# Your Telegram AI team

One bot, four teammates: Head of Marketing, Content Manager, Trader and AI Expert.

## Get two free things
1. **Bot token:** in Telegram, open @BotFather, send `/newbot` and follow the steps.
2. **AI key:** go to https://aistudio.google.com, sign in and create an API key. Leave billing off, so you can't be charged.

Keep both private.

## Start it
1. Install Python from https://www.python.org/downloads/ (3.9 or newer).
2. Unzip this folder.
3. **Windows:** double-click `start-windows.bat`.
   **Mac:** open Terminal, type `python3` and a space, drag `bot.py` into the window, and press Enter.
4. Paste your token and key when asked.
5. The window shows a link and a code. Open the link and send `/start` with that code. This makes you the owner; strangers can't use your bot.

The bot answers only while that window is open and the computer is awake.

## Use it in a group
Add the bot to the group, then send `/unlock` there yourself. Everyone in the group can then use it, and shares your daily free limit.

## Change the team
Edit the text files in `roles`. Changes apply to the next message.

## Good to know
- `/team` uses four AI messages from your free limit.
- Google may use free-tier messages to improve its products. Don't send passwords, customer data or bank details.
- The Trader has no live prices and can't place trades.
- `settings.json` holds your token and key. Don't share it. Delete it to run setup again.
- **Mac certificate error:** open Applications > Python 3.x and double-click `Install Certificates.command`.
