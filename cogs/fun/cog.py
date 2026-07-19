"""Fun / general-purpose commands. No external APIs — everything is
self-contained so it works with zero extra config or network deps."""
from __future__ import annotations

import random

import discord
from discord import app_commands
from discord.ext import commands

from utils import embeds

EIGHT_BALL_RESPONSES = [
    "It is certain.", "Without a doubt.", "Yes, definitely.", "You may rely on it.",
    "As I see it, yes.", "Most likely.", "Outlook good.", "Signs point to yes.",
    "Reply hazy, try again.", "Ask again later.", "Better not tell you now.",
    "Cannot predict now.", "Concentrate and ask again.", "Don't count on it.",
    "My reply is no.", "My sources say no.", "Outlook not so good.", "Very doubtful.",
]


class RPSView(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=30)
        self.author_id = author_id
        self.result: str | None = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("This isn't your game.", ephemeral=True)
            return False
        return True

    async def _play(self, interaction: discord.Interaction, choice: str) -> None:
        options = ["rock", "paper", "scissors"]
        bot_choice = random.choice(options)
        beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}

        if choice == bot_choice:
            outcome = "It's a tie!"
        elif beats[choice] == bot_choice:
            outcome = "You win! 🎉"
        else:
            outcome = "I win! 🤖"

        for child in self.children:
            child.disabled = True  # type: ignore[attr-defined]

        await interaction.response.edit_message(
            embed=embeds.brand(f"You chose **{choice}**, I chose **{bot_choice}**.\n\n**{outcome}**", title="Rock Paper Scissors"),
            view=self,
        )
        self.stop()

    @discord.ui.button(label="Rock", emoji="🪨")
    async def rock(self, interaction: discord.Interaction, _: discord.ui.Button):
        await self._play(interaction, "rock")

    @discord.ui.button(label="Paper", emoji="📄")
    async def paper(self, interaction: discord.Interaction, _: discord.ui.Button):
        await self._play(interaction, "paper")

    @discord.ui.button(label="Scissors", emoji="✂️")
    async def scissors(self, interaction: discord.Interaction, _: discord.ui.Button):
        await self._play(interaction, "scissors")


class Fun(commands.Cog):
    def __init__(self, bot: commands.AutoShardedBot):
        self.bot = bot

    @commands.hybrid_command(description="Ask the magic 8-ball a question.")
    @app_commands.describe(question="Your question")
    async def eightball(self, ctx: commands.Context, *, question: str):
        await ctx.send(embed=embeds.brand(f"**Q:** {question}\n**A:** {random.choice(EIGHT_BALL_RESPONSES)}", title="🎱 Magic 8-Ball"))

    @commands.hybrid_command(description="Flip a coin.")
    async def coinflip(self, ctx: commands.Context):
        await ctx.send(embed=embeds.brand(f"The coin landed on **{random.choice(['Heads', 'Tails'])}**!", title="🪙 Coin Flip"))

    @commands.hybrid_command(description="Roll a die.")
    @app_commands.describe(sides="Number of sides (default 6)")
    async def roll(self, ctx: commands.Context, sides: app_commands.Range[int, 2, 1000] = 6):
        await ctx.send(embed=embeds.brand(f"You rolled a **{random.randint(1, sides)}** (d{sides}).", title="🎲 Dice Roll"))

    @commands.hybrid_command(description="Play rock, paper, scissors against the bot.")
    async def rps(self, ctx: commands.Context):
        await ctx.send(embed=embeds.brand("Make your move!", title="Rock Paper Scissors"), view=RPSView(ctx.author.id))


async def setup(bot: commands.AutoShardedBot) -> None:
    await bot.add_cog(Fun(bot))
