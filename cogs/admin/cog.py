"""Server admin/config commands + bot stats (useful at multi-thousand-guild scale)."""
from __future__ import annotations

import platform
import time

import discord
from discord import app_commands
from discord.ext import commands

import discord as discord_module
from utils import embeds
from utils.checks import is_admin


class Admin(commands.Cog):
    def __init__(self, bot: commands.AutoShardedBot):
        self.bot = bot

    @commands.hybrid_command(description="Set the command prefix for this server.")
    @app_commands.describe(prefix="New prefix (max 10 characters)")
    @is_admin()
    async def setprefix(self, ctx: commands.Context, prefix: str):
        if len(prefix) > 10:
            return await ctx.send(embed=embeds.error("Prefix must be 10 characters or fewer."))
        await self.bot.pool.execute(
            "UPDATE guild_config SET prefix = $1 WHERE guild_id = $2", prefix, ctx.guild.id,
        )
        await self.bot.config_cache.invalidate(ctx.guild.id)
        await ctx.send(embed=embeds.success(f"Prefix set to `{prefix}`."))

    @commands.hybrid_command(description="Set the moderation log channel.")
    @app_commands.describe(channel="Channel for mod-action logs")
    @is_admin()
    async def setmodlog(self, ctx: commands.Context, channel: discord.TextChannel):
        await self.bot.pool.execute(
            "UPDATE guild_config SET mod_log_channel_id = $1 WHERE guild_id = $2", channel.id, ctx.guild.id,
        )
        await self.bot.config_cache.invalidate(ctx.guild.id)
        await ctx.send(embed=embeds.success(f"Mod-log channel set to {channel.mention}."))

    @commands.hybrid_command(description="Set the role applied by /timeout-adjacent mute workflows.")
    @app_commands.describe(role="Mute role")
    @is_admin()
    async def setmuterole(self, ctx: commands.Context, role: discord.Role):
        await self.bot.pool.execute(
            "UPDATE guild_config SET mute_role_id = $1 WHERE guild_id = $2", role.id, ctx.guild.id,
        )
        await self.bot.config_cache.invalidate(ctx.guild.id)
        await ctx.send(embed=embeds.success(f"Mute role set to {role.mention}."))

    @commands.hybrid_command(description="Set this server's currency name (for economy commands).")
    @app_commands.describe(name="Currency name, e.g. 'gold' or 'credits'")
    @is_admin()
    async def setcurrency(self, ctx: commands.Context, name: str):
        await self.bot.pool.execute(
            "UPDATE guild_config SET currency_name = $1 WHERE guild_id = $2", name[:32], ctx.guild.id,
        )
        await self.bot.config_cache.invalidate(ctx.guild.id)
        await ctx.send(embed=embeds.success(f"Currency renamed to **{name}**."))

    @commands.hybrid_command(description="View this server's current configuration.")
    @is_admin()
    async def config(self, ctx: commands.Context):
        cfg = await self.bot.config_cache.get(ctx.guild.id)
        def ch(cid): return f"<#{cid}>" if cid else "Not set"
        def role(rid): return f"<@&{rid}>" if rid else "Not set"
        embed = embeds.brand(
            f"**Prefix:** `{cfg['prefix']}`\n"
            f"**Mod log:** {ch(cfg['mod_log_channel_id'])}\n"
            f"**Mute role:** {role(cfg['mute_role_id'])}\n"
            f"**Level-up channel:** {ch(cfg['level_up_channel_id'])}\n"
            f"**Leveling enabled:** {cfg['leveling_enabled']}\n"
            f"**Ticket category:** {'set' if cfg['ticket_category_id'] else 'Not set'}\n"
            f"**Ticket log:** {ch(cfg['ticket_log_channel_id'])}\n"
            f"**Currency:** {cfg['currency_name']}",
            title=f"⚙️ Config — {ctx.guild.name}",
        )
        await ctx.send(embed=embed)

    automod = app_commands.Group(name="automod", description="Manage banned words auto-moderation.", default_permissions=discord.Permissions(manage_guild=True))

    @automod.command(name="addword", description="Add a word to the banned-words list.")
    async def automod_add(self, interaction: discord.Interaction, word: str):
        await self.bot.pool.execute(
            "UPDATE guild_config SET automod_banned_words = array_append(automod_banned_words, $1) WHERE guild_id = $2",
            word.lower(), interaction.guild_id,
        )
        await self.bot.config_cache.invalidate(interaction.guild_id)
        await interaction.response.send_message(embed=embeds.success(f"Added `{word}` to the banned-words list."), ephemeral=True)

    @automod.command(name="removeword", description="Remove a word from the banned-words list.")
    async def automod_remove(self, interaction: discord.Interaction, word: str):
        await self.bot.pool.execute(
            "UPDATE guild_config SET automod_banned_words = array_remove(automod_banned_words, $1) WHERE guild_id = $2",
            word.lower(), interaction.guild_id,
        )
        await self.bot.config_cache.invalidate(interaction.guild_id)
        await interaction.response.send_message(embed=embeds.success(f"Removed `{word}` from the banned-words list."), ephemeral=True)

    @commands.hybrid_command(description="Show bot statistics (useful for large multi-guild deployments).")
    async def botstats(self, ctx: commands.Context):
        uptime = int(time.time() - self.bot.start_time)
        hours, rem = divmod(uptime, 3600)
        minutes, seconds = divmod(rem, 60)

        embed = embeds.brand(
            f"**Guilds:** {len(self.bot.guilds)}\n"
            f"**Users (cached):** {sum(g.member_count or 0 for g in self.bot.guilds)}\n"
            f"**Shards (this process):** {self.bot.shard_count}\n"
            f"**Shard IDs:** {self.bot.shard_ids or 'all'}\n"
            f"**Uptime:** {hours}h {minutes}m {seconds}s\n"
            f"**Latency:** {round(self.bot.latency * 1000)}ms\n"
            f"**discord.py:** {discord_module.__version__} • **Python:** {platform.python_version()}",
            title="📊 Aegis Stats",
        )
        await ctx.send(embed=embed)


async def setup(bot: commands.AutoShardedBot) -> None:
    await bot.add_cog(Admin(bot))
