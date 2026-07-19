"""Economy: balance, daily, work, pay, bank, richest leaderboard."""
from __future__ import annotations

import datetime as dt
import random

import discord
from discord import app_commands
from discord.ext import commands

from config import settings
from utils import embeds
from utils.pagination import Paginator


async def _get_account(pool, guild_id: int, user_id: int) -> dict:
    row = await pool.fetchrow(
        "SELECT * FROM economy WHERE guild_id = $1 AND user_id = $2", guild_id, user_id
    )
    if row is None:
        await pool.execute(
            "INSERT INTO economy (guild_id, user_id) VALUES ($1, $2) ON CONFLICT DO NOTHING",
            guild_id, user_id,
        )
        return {"balance": 0, "bank": 0, "last_daily": None, "last_work": None}
    return dict(row)


class Economy(commands.Cog):
    def __init__(self, bot: commands.AutoShardedBot):
        self.bot = bot

    async def _currency(self, guild_id: int) -> str:
        cfg = await self.bot.config_cache.get(guild_id)
        return cfg["currency_name"]

    @commands.hybrid_command(description="Check your balance.")
    @app_commands.describe(member="Member to check")
    async def balance(self, ctx: commands.Context, member: discord.Member | None = None):
        member = member or ctx.author
        acc = await _get_account(self.bot.pool, ctx.guild.id, member.id)
        currency = await self._currency(ctx.guild.id)
        embed = embeds.brand(
            f"**Wallet:** {acc['balance']} {currency}\n**Bank:** {acc['bank']} {currency}\n**Net worth:** {acc['balance'] + acc['bank']} {currency}",
            title=f"{member.display_name}'s Balance",
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(description="Claim your daily reward.")
    async def daily(self, ctx: commands.Context):
        acc = await _get_account(self.bot.pool, ctx.guild.id, ctx.author.id)
        now = discord.utils.utcnow()
        if acc["last_daily"] and (now - acc["last_daily"]) < dt.timedelta(hours=24):
            remaining = dt.timedelta(hours=24) - (now - acc["last_daily"])
            hours, rem = divmod(int(remaining.total_seconds()), 3600)
            minutes = rem // 60
            return await ctx.send(embed=embeds.warning(f"You already claimed today. Come back in **{hours}h {minutes}m**."))

        await self.bot.pool.execute(
            """UPDATE economy SET balance = balance + $1, last_daily = now()
               WHERE guild_id = $2 AND user_id = $3""",
            settings.daily_amount, ctx.guild.id, ctx.author.id,
        )
        currency = await self._currency(ctx.guild.id)
        await ctx.send(embed=embeds.success(f"You claimed your daily **{settings.daily_amount}** {currency}!"))

    @commands.hybrid_command(description="Work for some coins.")
    async def work(self, ctx: commands.Context):
        acc = await _get_account(self.bot.pool, ctx.guild.id, ctx.author.id)
        now = discord.utils.utcnow()
        if acc["last_work"] and (now - acc["last_work"]) < dt.timedelta(seconds=settings.work_cooldown_seconds):
            remaining = dt.timedelta(seconds=settings.work_cooldown_seconds) - (now - acc["last_work"])
            minutes = int(remaining.total_seconds() // 60)
            return await ctx.send(embed=embeds.warning(f"You're tired. Try again in **{minutes}m**."))

        amount = random.randint(settings.work_min, settings.work_max)
        jobs = ["delivered packages", "debugged a Discord bot", "walked some dogs", "flipped burgers",
                "mowed lawns", "sold lemonade", "did freelance design work", "busked downtown"]
        job = random.choice(jobs)

        await self.bot.pool.execute(
            """UPDATE economy SET balance = balance + $1, last_work = now()
               WHERE guild_id = $2 AND user_id = $3""",
            amount, ctx.guild.id, ctx.author.id,
        )
        currency = await self._currency(ctx.guild.id)
        await ctx.send(embed=embeds.success(f"You {job} and earned **{amount}** {currency}!"))

    @commands.hybrid_command(description="Pay another member.")
    @app_commands.describe(member="Who to pay", amount="How much")
    async def pay(self, ctx: commands.Context, member: discord.Member, amount: app_commands.Range[int, 1, None]):
        if member.id == ctx.author.id:
            return await ctx.send(embed=embeds.error("You can't pay yourself."))
        if member.bot:
            return await ctx.send(embed=embeds.error("You can't pay a bot."))

        acc = await _get_account(self.bot.pool, ctx.guild.id, ctx.author.id)
        if acc["balance"] < amount:
            return await ctx.send(embed=embeds.error("You don't have enough coins."))

        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "UPDATE economy SET balance = balance - $1 WHERE guild_id = $2 AND user_id = $3",
                    amount, ctx.guild.id, ctx.author.id,
                )
                await conn.execute(
                    """INSERT INTO economy (guild_id, user_id, balance) VALUES ($1, $2, $3)
                       ON CONFLICT (guild_id, user_id) DO UPDATE SET balance = economy.balance + $3""",
                    ctx.guild.id, member.id, amount,
                )
        currency = await self._currency(ctx.guild.id)
        await ctx.send(embed=embeds.success(f"{ctx.author.mention} paid {member.mention} **{amount}** {currency}."))

    @commands.hybrid_command(description="Deposit coins into your bank (safe from theft-based features).")
    @app_commands.describe(amount="How much to deposit")
    async def deposit(self, ctx: commands.Context, amount: app_commands.Range[int, 1, None]):
        acc = await _get_account(self.bot.pool, ctx.guild.id, ctx.author.id)
        if acc["balance"] < amount:
            return await ctx.send(embed=embeds.error("You don't have that much in your wallet."))
        await self.bot.pool.execute(
            "UPDATE economy SET balance = balance - $1, bank = bank + $1 WHERE guild_id = $2 AND user_id = $3",
            amount, ctx.guild.id, ctx.author.id,
        )
        await ctx.send(embed=embeds.success(f"Deposited **{amount}** into your bank."))

    @commands.hybrid_command(description="Withdraw coins from your bank.")
    @app_commands.describe(amount="How much to withdraw")
    async def withdraw(self, ctx: commands.Context, amount: app_commands.Range[int, 1, None]):
        acc = await _get_account(self.bot.pool, ctx.guild.id, ctx.author.id)
        if acc["bank"] < amount:
            return await ctx.send(embed=embeds.error("You don't have that much in your bank."))
        await self.bot.pool.execute(
            "UPDATE economy SET balance = balance + $1, bank = bank - $1 WHERE guild_id = $2 AND user_id = $3",
            amount, ctx.guild.id, ctx.author.id,
        )
        await ctx.send(embed=embeds.success(f"Withdrew **{amount}** from your bank."))

    @commands.hybrid_command(description="Show the richest members.")
    async def richest(self, ctx: commands.Context):
        rows = await self.bot.pool.fetch(
            "SELECT user_id, balance + bank AS net FROM economy WHERE guild_id = $1 ORDER BY net DESC LIMIT 100",
            ctx.guild.id,
        )
        if not rows:
            return await ctx.send(embed=embeds.info("No one has any coins yet."))

        currency = await self._currency(ctx.guild.id)
        medals = {0: "🥇", 1: "🥈", 2: "🥉"}
        lines = [f"{medals.get(i, f'`#{i+1}`')} <@{r['user_id']}> — {r['net']} {currency}" for i, r in enumerate(rows)]
        chunks = ["\n".join(lines[i:i + 10]) for i in range(0, len(lines), 10)]
        pages = [embeds.brand(chunk, title=f"💰 {ctx.guild.name} Richest") for chunk in chunks]
        if len(pages) == 1:
            await ctx.send(embed=pages[0])
        else:
            await ctx.send(embed=pages[0], view=Paginator(pages, ctx.author.id))


async def setup(bot: commands.AutoShardedBot) -> None:
    await bot.add_cog(Economy(bot))
