"""Consistent embed styling across the whole bot."""
from __future__ import annotations

import datetime as dt

import discord

COLOR_SUCCESS = 0x57F287
COLOR_ERROR = 0xED4245
COLOR_WARNING = 0xFEE75C
COLOR_INFO = 0x5865F2
COLOR_BRAND = 0x2B2D42


def _base(description: str, color: int, title: str | None = None) -> discord.Embed:
    embed = discord.Embed(description=description, color=color, timestamp=dt.datetime.now(dt.timezone.utc))
    if title:
        embed.title = title
    return embed


def success(description: str, title: str | None = "Success") -> discord.Embed:
    return _base(description, COLOR_SUCCESS, title)


def error(description: str, title: str | None = "Error") -> discord.Embed:
    return _base(description, COLOR_ERROR, title)


def warning(description: str, title: str | None = "Warning") -> discord.Embed:
    return _base(description, COLOR_WARNING, title)


def info(description: str, title: str | None = None) -> discord.Embed:
    return _base(description, COLOR_INFO, title)


def brand(description: str, title: str | None = None) -> discord.Embed:
    return _base(description, COLOR_BRAND, title)
