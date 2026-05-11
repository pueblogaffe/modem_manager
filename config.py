"""Configuration module for the Modem Manager Telegram Bot."""

import os
from dotenv import load_dotenv

load_dotenv()

# Telegram Bot Token (get from @BotFather)
BOT_TOKEN = os.getenv("BOT_TOKEN", "")

# Authorized Telegram user IDs (comma-separated in .env)
# Only these users can control the bot
AUTHORIZED_USERS = [
    int(uid.strip())
    for uid in os.getenv("AUTHORIZED_USERS", "").split(",")
    if uid.strip()
]

# Network interface to monitor (e.g., br-lan, eth0, wlan0)
NETWORK_INTERFACE = os.getenv("NETWORK_INTERFACE", "br-lan")

# Path to store device database
DB_PATH = os.getenv("DB_PATH", "devices.json")
