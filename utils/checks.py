"""Reusable permission checks + moderation hierarchy helpers.

IMPORTANT: for hybrid commands (both /slash and !prefix from one
definition), permission checks MUST be built with
`discord.ext.commands.check()`, not `discord.app_commands.check()`.
The app_commands variant only gets enforced when the command is
invoked as a slash command — the prefix-invocation path silently
skips it. commands.check() is enforced on both paths, which is why
every check below is ctx-based rather than interaction-based.
"""
from __future__ import annotations

import discord
from discord.ext import commands


class ModerationError(commands.CheckFailure):
    pass


def is_mod():
    async def predicate(ctx: commands.Context) -> bool:
        if not isinstance(ctx.author, discord.Member):
            raise ModerationError("This command can only be used in a server.")
        perms = ctx.author.guild_permissions
        if perms.kick_members or perms.ban_members or perms.moderate_members or perms.manage_guild:
            return True
        raise ModerationError("You need moderation permissions to use this command.")
    return commands.check(predicate)


def is_admin():
    async def predicate(ctx: commands.Context) -> bool:
        if not isinstance(ctx.author, discord.Member):
            raise ModerationError("This command can only be used in a server.")
        if ctx.author.guild_permissions.manage_guild:
            return True
        raise ModerationError("You need the **Manage Server** permission to use this command.")
    return commands.check(predicate)


def can_moderate(actor: discord.Member, target: discord.Member) -> str | None:
    """Returns an error string if actor cannot moderate target, else None."""
    guild = actor.guild
    if target == guild.owner:
        return "You can't moderate the server owner."
    if target == actor:
        return "You can't target yourself."
    if target.top_role >= actor.top_role and actor != guild.owner:
        return "You can't moderate someone with an equal or higher role than you."
    if target.top_role >= guild.me.top_role:
        return "My highest role is below theirs — I can't act on this member."
    return None
