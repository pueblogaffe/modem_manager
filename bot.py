#!/usr/bin/env python3
"""
Telegram Bot for Home Device Management.
Allows blocking/unblocking internet access for devices by MAC address.
"""

import logging
from functools import wraps

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

from config import BOT_TOKEN, AUTHORIZED_USERS
from device_manager import DeviceManager

# Logging setup
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Device Manager instance
dm = DeviceManager()

# Conversation states
WAITING_MAC_BLOCK = 1
WAITING_MAC_UNBLOCK = 2
WAITING_NAME_MAC = 3
WAITING_NAME_VALUE = 4


# === Auth Decorator ===
def authorized(func):
    """Decorator to restrict access to authorized users only."""
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        if AUTHORIZED_USERS and user_id not in AUTHORIZED_USERS:
            await update.message.reply_text(
                "Unauthorized. Your ID: `{}`".format(user_id),
                parse_mode="Markdown",
            )
            logger.warning(f"Unauthorized access attempt by user {user_id}")
            return
        return await func(update, context)
    return wrapper


# === Command Handlers ===

@authorized
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    welcome = (
        "Welcome to *Home Device Manager Bot*\n\n"
        "Available commands:\n"
        "/devices - List connected devices\n"
        "/blocked - List blocked devices\n"
        "/block - Block a device by MAC\n"
        "/unblock - Unblock a device by MAC\n"
        "/setname - Set device friendly name\n"
        "/help - Show this help message\n"
    )
    await update.message.reply_text(welcome, parse_mode="Markdown")


@authorized
async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command."""
    await cmd_start(update, context)


@authorized
async def cmd_devices(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all connected devices."""
    await update.message.reply_text("Scanning network...")
    devices = dm.get_connected_devices()

    if not devices:
        await update.message.reply_text("No devices found on the network.")
        return

    text = "*Connected Devices:*\n\n"
    for i, dev in enumerate(devices, 1):
        status = "BLOCKED" if dev["blocked"] else dev["state"]
        name = dev["name"] or "Unknown"
        text += (
            f"{i}. *{name}*\n"
            f"   IP: `{dev['ip']}`\n"
            f"   MAC: `{dev['mac']}`\n"
            f"   Status: {status}\n\n"
        )

    # Add inline buttons for quick actions
    keyboard = []
    for dev in devices:
        if dev["blocked"]:
            btn_text = f"Unblock {dev['name'] or dev['mac']}"
            callback = f"unblock:{dev['mac']}"
        else:
            btn_text = f"Block {dev['name'] or dev['mac']}"
            callback = f"block:{dev['mac']}"
        keyboard.append([InlineKeyboardButton(btn_text, callback_data=callback)])

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=reply_markup)


@authorized
async def cmd_blocked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all blocked devices."""
    blocked = dm.get_blocked_devices()

    if not blocked:
        await update.message.reply_text("No blocked devices.")
        return

    text = "*Blocked Devices:*\n\n"
    keyboard = []
    for i, dev in enumerate(blocked, 1):
        name = dev["name"] or dev["mac"]
        text += (
            f"{i}. *{name}*\n"
            f"   MAC: `{dev['mac']}`\n"
            f"   Blocked at: {dev['blocked_at']}\n\n"
        )
        keyboard.append([
            InlineKeyboardButton(
                f"Unblock {name}",
                callback_data=f"unblock:{dev['mac']}"
            )
        ])

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=reply_markup)


@authorized
async def cmd_block(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start blocking a device - ask for MAC address."""
    # Check if MAC was provided as argument
    if context.args:
        mac = context.args[0]
        success, msg = dm.block_device(mac)
        emoji = "\u2705" if success else "\u274c"
        await update.message.reply_text(f"{emoji} {msg}")
        return ConversationHandler.END

    await update.message.reply_text(
        "Enter the MAC address to block:\n"
        "(Format: `AA:BB:CC:DD:EE:FF`)\n\n"
        "Send /cancel to abort.",
        parse_mode="Markdown",
    )
    return WAITING_MAC_BLOCK


@authorized
async def cmd_unblock(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start unblocking a device - ask for MAC or show list."""
    # Check if MAC was provided as argument
    if context.args:
        mac = context.args[0]
        success, msg = dm.unblock_device(mac)
        emoji = "\u2705" if success else "\u274c"
        await update.message.reply_text(f"{emoji} {msg}")
        return ConversationHandler.END

    blocked = dm.get_blocked_devices()
    if not blocked:
        await update.message.reply_text("No blocked devices to unblock.")
        return ConversationHandler.END

    text = "Select a device to unblock or enter MAC address:\n\n"
    keyboard = []
    for dev in blocked:
        name = dev["name"] or dev["mac"]
        keyboard.append([
            InlineKeyboardButton(name, callback_data=f"unblock:{dev['mac']}")
        ])

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(text, reply_markup=reply_markup)
    return WAITING_MAC_UNBLOCK


@authorized
async def cmd_setname(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Set a friendly name for a device."""
    if context.args and len(context.args) >= 2:
        mac = context.args[0]
        name = " ".join(context.args[1:])
        success, msg = dm.set_device_name(mac, name)
        emoji = "\u2705" if success else "\u274c"
        await update.message.reply_text(f"{emoji} {msg}")
        return ConversationHandler.END

    await update.message.reply_text(
        "Enter the MAC address:\n"
        "(Format: `AA:BB:CC:DD:EE:FF`)\n\n"
        "Send /cancel to abort.",
        parse_mode="Markdown",
    )
    return WAITING_NAME_MAC


async def receive_mac_block(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive MAC address and block it."""
    mac = update.message.text.strip()
    success, msg = dm.block_device(mac)
    emoji = "\u2705" if success else "\u274c"
    await update.message.reply_text(f"{emoji} {msg}")
    return ConversationHandler.END


async def receive_mac_unblock(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive MAC address and unblock it."""
    mac = update.message.text.strip()
    success, msg = dm.unblock_device(mac)
    emoji = "\u2705" if success else "\u274c"
    await update.message.reply_text(f"{emoji} {msg}")
    return ConversationHandler.END


async def receive_name_mac(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive MAC address for naming."""
    mac = update.message.text.strip()
    context.user_data["naming_mac"] = mac
    await update.message.reply_text("Now enter the device name:")
    return WAITING_NAME_VALUE


async def receive_name_value(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive device name and save it."""
    name = update.message.text.strip()
    mac = context.user_data.get("naming_mac", "")
    success, msg = dm.set_device_name(mac, name)
    emoji = "\u2705" if success else "\u274c"
    await update.message.reply_text(f"{emoji} {msg}")
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Cancel current conversation."""
    await update.message.reply_text("Operation cancelled.")
    return ConversationHandler.END


# === Callback Query Handler (Inline Buttons) ===

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle inline button clicks."""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    if AUTHORIZED_USERS and user_id not in AUTHORIZED_USERS:
        await query.edit_message_text("Unauthorized.")
        return

    data = query.data
    if data.startswith("block:"):
        mac = data.split(":", 1)[1]
        success, msg = dm.block_device(mac)
        emoji = "\u2705" if success else "\u274c"
        await query.edit_message_text(f"{emoji} {msg}")
    elif data.startswith("unblock:"):
        mac = data.split(":", 1)[1]
        success, msg = dm.unblock_device(mac)
        emoji = "\u2705" if success else "\u274c"
        await query.edit_message_text(f"{emoji} {msg}")


# === Main ===

def main():
    """Start the bot."""
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN is not set. Please configure .env file.")
        return

    # Restore blocking rules from database
    dm.restore_rules()

    # Build application
    app = Application.builder().token(BOT_TOKEN).build()

    # Conversation handler for /block
    block_conv = ConversationHandler(
        entry_points=[CommandHandler("block", cmd_block)],
        states={
            WAITING_MAC_BLOCK: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_mac_block)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    # Conversation handler for /unblock
    unblock_conv = ConversationHandler(
        entry_points=[CommandHandler("unblock", cmd_unblock)],
        states={
            WAITING_MAC_UNBLOCK: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_mac_unblock)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    # Conversation handler for /setname
    setname_conv = ConversationHandler(
        entry_points=[CommandHandler("setname", cmd_setname)],
        states={
            WAITING_NAME_MAC: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_name_mac)
            ],
            WAITING_NAME_VALUE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_name_value)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    # Register handlers
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("devices", cmd_devices))
    app.add_handler(CommandHandler("blocked", cmd_blocked))
    app.add_handler(block_conv)
    app.add_handler(unblock_conv)
    app.add_handler(setname_conv)
    app.add_handler(CallbackQueryHandler(button_callback))

    # Start polling
    logger.info("Bot started. Polling for messages...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
