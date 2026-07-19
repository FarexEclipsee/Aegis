"""Leveling: rank, leaderboard, level roles, admin config."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from cogs.events.cog import xp_for_level
from utils import embeds
from utils.checks import is_admin
from utils.pagination import Paginator


class Leveling(commands.Cog):
    def __init__(self, bot: commands.AutoShardedBot):
        self.bot = bot

    @commands.hybrid_command(description="Check your (or someone else's) rank.")
    @app_commands.describe(member="Member to check")
    async def rank(self, ctx: commands.Context, member: discord.Member | None = None):
        member = member or ctx.author
        row = await self.bot.pool.fetchrow(
            "SELECT xp, level, total_messages FROM levels WHERE guild_id = $1 AND user_id = $2",
            ctx.guild.id, member.id,
        )
        if row is None:
            return await ctx.send(embed=embeds.info(f"{member.mention} hasn't earned any XP yet."))

        rank_row = await self.bot.pool.fetchrow(
            "SELECT COUNT(*) + 1 AS rank FROM levels WHERE guild_id = $1 AND xp > $2",
            ctx.guild.id, row["xp"],
        )

        next_xp = xp_for_level(row["level"] + 1)
        this_xp = xp_for_level(row["level"])
        progress = row["xp"] - this_xp
        needed = next_xp - this_xp
        bar_len = 20
        filled = int(bar_len * progress / needed) if needed else bar_len
        bar = "█" * filled + "░" * (bar_len - filled)

        embed = embeds.brand(
            f"**Level {row['level']}** • Rank #{rank_row['rank']}\n"
            f"`{bar}` {progress}/{needed} XP\n"
            f"Total XP: **{row['xp']}** • Messages: **{row['total_messages']}**",
            title=f"{member.display_name}'s Rank",
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(description="Show the server's XP leaderboard.")
    async def leaderboard(self, ctx: commands.Context):
        rows = await self.bot.pool.fetch(
            "SELECT user_id, xp, level FROM levels WHERE guild_id = $1 ORDER BY xp DESC LIMIT 100",
            ctx.guild.id,
        )
        if not rows:
            return await ctx.send(embed=embeds.info("No one has earned XP yet."))

        medals = {0: "🥇", 1: "🥈", 2: "🥉"}
        lines = []
        for i, r in enumerate(rows):
            prefix = medals.get(i, f"`#{i + 1}`")
            lines.append(f"{prefix} <@{r['user_id']}> — Level **{r['level']}** ({r['xp']} XP)")

        chunks = ["\n".join(lines[i:i + 10]) for i in range(0, len(lines), 10)]
        pages = [embeds.brand(chunk, title=f"🏆 {ctx.guild.name} Leaderboard") for chunk in chunks]
        if len(pages) == 1:
            await ctx.send(embed=pages[0])
        else:
            await ctx.send(embed=pages[0], view=Paginator(pages, ctx.author.id))

    # ---------------- admin config ----------------

    levelconfig = app_commands.Group(name="levelconfig", description="Configure the leveling system.", default_permissions=discord.Permissions(manage_guild=True))

    @levelconfig.command(name="channel", description="Set the channel for level-up announcements.")
    async def levelconfig_channel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.bot.pool.execute(
            "UPDATE guild_config SET level_up_channel_id = $1 WHERE guild_id = $2",
            channel.id, interaction.guild_id,
        )
        await self.bot.config_cache.invalidate(interaction.guild_id)
        await interaction.response.send_message(embed=embeds.success(f"Level-up messages will now go to {channel.mention}."))

    @levelconfig.command(name="message", description="Set the level-up message. Use {user} and {level}.")
    async def levelconfig_message(self, interaction: discord.Interaction, message: str):
        await self.bot.pool.execute(
            "UPDATE guild_config SET level_up_message = $1 WHERE guild_id = $2",
            message, interaction.guild_id,
        )
        await self.bot.config_cache.invalidate(interaction.guild_id)
        await interaction.response.send_message(embed=embeds.success("Level-up message updated."))

    @levelconfig.command(name="toggle", description="Enable or disable the leveling system.")
    async def levelconfig_toggle(self, interaction: discord.Interaction, enabled: bool):
        await self.bot.pool.execute(
            "UPDATE guild_config SET leveling_enabled = $1 WHERE guild_id = $2",
            enabled, interaction.guild_id,
        )
        await self.bot.config_cache.invalidate(interaction.guild_id)
        await interaction.response.send_message(embed=embeds.success(f"Leveling is now **{'enabled' if enabled else 'disabled'}**."))

    @levelconfig.command(name="role", description="Assign a role reward for reaching a level.")
    async def levelconfig_role(self, interaction: discord.Interaction, level: app_commands.Range[int, 1, 1000], role: discord.Role):
        await self.bot.pool.execute(
            """INSERT INTO level_roles (guild_id, level, role_id) VALUES ($1, $2, $3)
               ON CONFLICT (guild_id, level) DO UPDATE SET role_id = $3""",
            interaction.guild_id, level, role.id,
        )
        await interaction.response.send_message(embed=embeds.success(f"Members reaching level **{level}** will now receive {role.mention}."))

    @commands.hybrid_command(description="Admin: set a member's level directly.")
    @is_admin()
    async def setlevel(self, ctx: commands.Context, member: discord.Member, level: app_commands.Range[int, 0, 1000]):
        xp = xp_for_level(level)
        await self.bot.pool.execute(
            """INSERT INTO levels (guild_id, user_id, xp, level) VALUES ($1, $2, $3, $4)
               ON CONFLICT (guild_id, user_id) DO UPDATE SET xp = $3, level = $4""",
            ctx.guild.id, member.id, xp, level,
        )
        await ctx.send(embed=embeds.success(f"Set {member.mention}'s level to **{level}**."))


async def setup(bot: commands.AutoShardedBot) -> None:
    await bot.add_cog(Leveling(bot))
