# Battle Tanks Discord Ranking Bot

This bot automatically collects ranking data from TinkerBot in a Discord server.

## Features

- Automatic ranking update (configurable interval)
- Pagination support (!r, !r 14, etc.) to build Top 50
- JSON export (top50_ranking.json)
- Optional Cloudflare endpoint integration
- Manual DM trigger (!r)

## Setup

1. Install dependencies:

pip install -r requirements.txt

2. Create a .env file:

DISCORD_TOKEN=YOUR_TOKEN
GUILD_ID=YOUR_GUILD_ID
COMMANDS_CHANNEL_ID=YOUR_CHANNEL_ID
TINKERBOT_USER_ID=YOUR_TINKERBOT_ID

RANKING_INTERVAL_MINUTES=10
RANKING_JSON_PATH=top50_ranking.json

3. Run:

python bot.py

## Security

- Never commit your .env file
- Never share your Discord token
