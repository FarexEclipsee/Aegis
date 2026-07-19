"""Ticket system: panel with a persistent button, per-ticket channels,
claim/close, and admin setup."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from utils import embeds
from utils.checks import is_admin, is_mod

PANEL_CUSTOM_ID = "aegis:ticket:create"
CLAIM_CUSTOM_ID = "aegis:ticket:claim"
CLOSE_CUSTOM_ID = "aegis:ticket:close"


class TicketPanelView(discord.ui.View):
    """Persistent view shown on the ticket panel message."""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Open a Ticket", emoji="🎫", style=discord.ButtonStyle.primary, custom_id=PANEL_CUSTOM_ID)
    async def open_ticket(self, interaction: discord.Interaction, _: discord.ui.Button):
        bot = interaction.client
        guild = interaction.guild
        cfg = await bot.config_cache.get(guild.id)

        existing = await bot.pool.fetchrow(
            "SELECT channel_id FROM tickets WHERE guild_id = $1 AND user_id = $2 AND status = 'open'",
            guild.id, interaction.user.id,
        )
        if existing:
            channel = guild.get_channel(existing["channel_id"])
            if channel:
                return await interaction.response.send_message(
                    embed=embeds.warning(f"You already have an open ticket: {channel.mention}"), ephemeral=True
                )

        await interaction.response.defer(ephemeral=True)

        category = guild.get_channel(cfg["ticket_category_id"]) if cfg["ticket_category_id"] else None
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        channel_name = f"ticket-{interaction.user.name}".lower()[:90]
        channel = await guild.create_text_channel(
            channel_name, category=category, overwrites=overwrites,
            reason=f"Ticket opened by {interaction.user}",
        )

        await bot.pool.execute(
            "INSERT INTO tickets (guild_id, channel_id, user_id) VALUES ($1, $2, $3)",
            guild.id, channel.id, interaction.user.id,
        )

        embed = embeds.brand(
            f"{interaction.user.mention} — support will be with you shortly.\nDescribe your issue in as much detail as possible.",
            title="🎫 New Ticket",
        )
        await channel.send(embed=embed, view=TicketManageView())
        await interaction.followup.send(embed=embeds.success(f"Ticket created: {channel.mention}"), ephemeral=True)


class TicketManageView(discord.ui.View):
    """Persistent view shown inside a ticket channel (claim/close)."""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Claim", emoji="🙋", style=discord.ButtonStyle.secondary, custom_id=CLAIM_CUSTOM_ID)
    async def claim(self, interaction: discord.Interaction, _: discord.ui.Button):
        bot = interaction.client
        row = await bot.pool.fetchrow(
            "SELECT * FROM tickets WHERE guild_id = $1 AND channel_id = $2",
            interaction.guild_id, interaction.channel_id,
        )
        if row is None or row["status"] != "open":
            return await interaction.response.send_message(embed=embeds.error("This ticket is closed."), ephemeral=True)

        await bot.pool.execute(
            "UPDATE tickets SET claimed_by = $1 WHERE channel_id = $2", interaction.user.id, interaction.channel_id,
        )
        await interaction.response.send_message(embed=embeds.success(f"{interaction.user.mention} claimed this ticket."))

    @discord.ui.button(label="Close", emoji="🔒", style=discord.ButtonStyle.danger, custom_id=CLOSE_CUSTOM_ID)
    async def close(self, interaction: discord.Interaction, _: discord.ui.Button):
        bot = interaction.client
        row = await bot.pool.fetchrow(
            "SELECT * FROM tickets WHERE guild_id = $1 AND channel_id = $2",
            interaction.guild_id, interaction.channel_id,
        )
        if row is None or row["status"] != "open":
            return await interaction.response.send_message(embed=embeds.error("This ticket is already closed."), ephemeral=True)

        await interaction.response.send_message(embed=embeds.warning("Closing this ticket in 5 seconds..."))
        await bot.pool.execute(
            "UPDATE tickets SET status = 'closed', closed_at = now() WHERE channel_id = $1",
            interaction.channel_id,
        )

        cfg = await bot.config_cache.get(interaction.guild_id)
        if cfg["ticket_log_channel_id"]:
            log_channel = interaction.guild.get_channel(cfg["ticket_log_channel_id"])
            if log_channel:
                opener = interaction.guild.get_member(row["user_id"])
                await log_channel.send(embed=embeds.info(
                    f"Ticket **#{row['id']}** ({interaction.channel.name}) opened by "
                    f"{opener.mention if opener else row['user_id']} was closed by {interaction.user.mention}."
                ))

        import asyncio
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete(reason=f"Ticket closed by {interaction.user}")
        except discord.NotFound:
            pass


class Tickets(commands.Cog):
    def __init__(self, bot: commands.AutoShardedBot):
        self.bot = bot

    ticket = app_commands.Group(name="ticketsetup", description="Configure the ticket system.", default_permissions=discord.Permissions(manage_guild=True))

    @ticket.command(name="panel", description="Post the ticket-creation panel in a channel.")
    async def panel(self, interaction: discord.Interaction, channel: discord.TextChannel, title: str = "Need Help?", description: str = "Click the button below to open a private support ticket."):
        embed = embeds.brand(description, title=title)
        message = await channel.send(embed=embed, view=TicketPanelView())
        await self.bot.pool.execute(
            "INSERT INTO ticket_panels (guild_id, channel_id, message_id) VALUES ($1, $2, $3)",
            interaction.guild_id, channel.id, message.id,
        )
        await interaction.response.send_message(embed=embeds.success(f"Ticket panel posted in {channel.mention}."), ephemeral=True)

    @ticket.command(name="category", description="Set the category new ticket channels are created under.")
    async def category(self, interaction: discord.Interaction, category: discord.CategoryChannel):
        await self.bot.pool.execute(
            "UPDATE guild_config SET ticket_category_id = $1 WHERE guild_id = $2", category.id, interaction.guild_id,
        )
        await self.bot.config_cache.invalidate(interaction.guild_id)
        await interaction.response.send_message(embed=embeds.success(f"New tickets will be created under **{category.name}**."), ephemeral=True)

    @ticket.command(name="logchannel", description="Set the channel where closed-ticket logs are posted.")
    async def logchannel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await self.bot.pool.execute(
            "UPDATE guild_config SET ticket_log_channel_id = $1 WHERE guild_id = $2", channel.id, interaction.guild_id,
        )
        await self.bot.config_cache.invalidate(interaction.guild_id)
        await interaction.response.send_message(embed=embeds.success(f"Ticket logs will be posted in {channel.mention}."), ephemeral=True)

    @commands.hybrid_command(description="Add a member to the current ticket.")
    @is_mod()
    async def ticketadd(self, ctx: commands.Context, member: discord.Member):
        row = await self.bot.pool.fetchrow(
            "SELECT * FROM tickets WHERE channel_id = $1 AND status = 'open'", ctx.channel.id
        )
        if row is None:
            return await ctx.send(embed=embeds.error("This isn't an open ticket channel."))
        await ctx.channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True)
        await ctx.send(embed=embeds.success(f"Added {member.mention} to this ticket."))

    @commands.hybrid_command(description="Remove a member from the current ticket.")
    @is_mod()
    async def ticketremove(self, ctx: commands.Context, member: discord.Member):
        row = await self.bot.pool.fetchrow(
            "SELECT * FROM tickets WHERE channel_id = $1 AND status = 'open'", ctx.channel.id
        )
        if row is None:
            return await ctx.send(embed=embeds.error("This isn't an open ticket channel."))
        await ctx.channel.set_permissions(member, overwrite=None)
        await ctx.send(embed=embeds.success(f"Removed {member.mention} from this ticket."))


async def setup(bot: commands.AutoShardedBot) -> None:
    bot.add_view(TicketManageView())
    await bot.add_cog(Tickets(bot))
