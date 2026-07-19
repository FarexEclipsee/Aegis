"""Utility: ping, userinfo, serverinfo, avatar, help."""
from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands

from utils import embeds

CATEGORY_COMMANDS = {
    "Moderation": ["warn", "warnings", "clearwarnings", "kick", "ban", "unban", "timeout", "untimeout", "purge"],
    "Leveling": ["rank", "leaderboard", "setlevel", "levelconfig"],
    "Economy": ["balance", "daily", "work", "pay", "deposit", "withdraw", "richest"],
    "Tickets": ["ticketsetup", "ticketadd", "ticketremove"],
    "Fun": ["eightball", "coinflip", "roll", "rps"],
    "Utility": ["ping", "userinfo", "serverinfo", "avatar", "help"],
    "Admin": ["setprefix", "setmodlog", "setmuterole", "config", "botstats", "automod"],
}


class Utility(commands.Cog):
    def __init__(self, bot: commands.AutoShardedBot):
        self.bot = bot

    @commands.hybrid_command(description="Check the bot's latency.")
    async def ping(self, ctx: commands.Context):
        start = time.perf_counter()
        message = await ctx.send(embed=embeds.info("Pinging..."))
        elapsed = (time.perf_counter() - start) * 1000
        shard = ctx.guild.shard_id if ctx.guild else 0
        await message.edit(embed=embeds.brand(
            f"**Gateway:** {round(self.bot.latency * 1000)}ms\n**Roundtrip:** {round(elapsed)}ms\n**Shard:** {shard}",
            title="🏓 Pong!",
        ))

    @commands.hybrid_command(description="Get info about a member.")
    @app_commands.describe(member="Member to inspect")
    async def userinfo(self, ctx: commands.Context, member: discord.Member | None = None):
        member = member or ctx.author
        roles = [r.mention for r in reversed(member.roles) if r != ctx.guild.default_role]
        embed = embeds.brand(
            f"**Joined server:** <t:{int(member.joined_at.timestamp())}:R>\n"
            f"**Account created:** <t:{int(member.created_at.timestamp())}:R>\n"
            f"**Roles ({len(roles)}):** {' '.join(roles[:15]) if roles else 'None'}",
            title=f"{member} ({member.id})",
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(description="Get info about this server.")
    async def serverinfo(self, ctx: commands.Context):
        guild = ctx.guild
        embed = embeds.brand(
            f"**Owner:** <@{guild.owner_id}>\n"
            f"**Members:** {guild.member_count}\n"
            f"**Channels:** {len(guild.channels)}\n"
            f"**Roles:** {len(guild.roles)}\n"
            f"**Created:** <t:{int(guild.created_at.timestamp())}:R>\n"
            f"**Shard:** {guild.shard_id}",
            title=guild.name,
        )
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(description="Show a member's avatar.")
    @app_commands.describe(member="Member to inspect")
    async def avatar(self, ctx: commands.Context, member: discord.Member | None = None):
        member = member or ctx.author
        embed = embeds.brand("", title=f"{member.display_name}'s avatar")
        embed.set_image(url=member.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="help", description="List all commands.")
    @app_commands.describe(category="Optional category to filter by")
    async def help_command(self, ctx: commands.Context, category: str | None = None):
        prefix = (await self.bot.config_cache.get(ctx.guild.id))["prefix"] if ctx.guild else "!"

        if category:
            match = next((c for c in CATEGORY_COMMANDS if c.lower() == category.lower()), None)
            if not match:
                return await ctx.send(embed=embeds.error(f"Unknown category. Choose from: {', '.join(CATEGORY_COMMANDS)}"))
            cmds = ", ".join(f"`{c}`" for c in CATEGORY_COMMANDS[match])
            return await ctx.send(embed=embeds.brand(cmds, title=f"{match} Commands"))

        embed = embeds.brand(
            f"Use `{prefix}help <category>` or `/help category:<name>` for details.\nAll commands also work as `/slash` commands.",
            title="Aegis — Command Categories",
        )
        for cat, cmds in CATEGORY_COMMANDS.items():
            embed.add_field(name=cat, value=", ".join(f"`{c}`" for c in cmds[:5]) + ("..." if len(cmds) > 5 else ""), inline=False)
        await ctx.send(embed=embed)


async def setup(bot: commands.AutoShardedBot) -> None:
    await bot.add_cog(Utility(bot))
