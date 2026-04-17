from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.db.models import AlertRule


def build_alert_rule_keyboard(rule: AlertRule) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Disable" if rule.is_enabled else "Enable",
                    callback_data=f"ar|toggle|{rule.id}|{'0' if rule.is_enabled else '1'}",
                )
            ],
            [
                InlineKeyboardButton(text="Info", callback_data=f"ar|sev|{rule.id}|info"),
                InlineKeyboardButton(text="Warn", callback_data=f"ar|sev|{rule.id}|warning"),
                InlineKeyboardButton(text="Crit", callback_data=f"ar|sev|{rule.id}|critical"),
            ],
            [
                InlineKeyboardButton(text="CD off", callback_data=f"ar|cd|{rule.id}|0"),
                InlineKeyboardButton(text="CD 5m", callback_data=f"ar|cd|{rule.id}|300"),
                InlineKeyboardButton(text="CD 15m", callback_data=f"ar|cd|{rule.id}|900"),
                InlineKeyboardButton(text="CD 60m", callback_data=f"ar|cd|{rule.id}|3600"),
            ],
            [
                InlineKeyboardButton(text="V off", callback_data=f"ar|val|{rule.id}|off"),
                InlineKeyboardButton(text="V 1", callback_data=f"ar|val|{rule.id}|1"),
                InlineKeyboardButton(text="V 5", callback_data=f"ar|val|{rule.id}|5"),
                InlineKeyboardButton(text="V 10", callback_data=f"ar|val|{rule.id}|10"),
            ],
            [
                InlineKeyboardButton(text="% off", callback_data=f"ar|pct|{rule.id}|off"),
                InlineKeyboardButton(text="% 5", callback_data=f"ar|pct|{rule.id}|5"),
                InlineKeyboardButton(text="% 10", callback_data=f"ar|pct|{rule.id}|10"),
                InlineKeyboardButton(text="% 20", callback_data=f"ar|pct|{rule.id}|20"),
            ],
            [
                InlineKeyboardButton(text="Quiet off", callback_data=f"ar|qh|{rule.id}|off"),
                InlineKeyboardButton(text="Quiet 23-8", callback_data=f"ar|qh|{rule.id}|23-8"),
            ],
        ]
    )
