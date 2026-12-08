import random
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from utils.db import supabase, get_guild_config

WORDS = ["apple", "blue", "castle", "dragon", "eagle", "forest", "gold", "harbor", "island", "knight", "light", "mountain", "ocean", "river", "shield", "storm", "tiger", "valley"]

class VerifyButton(discord.ui.View):
    def __init__(self, roblox_id: int, roblox_name: str, code: str):
        super().__init__(timeout=300)
        self.roblox_id = roblox_id
        self.roblox_name = roblox_name
        self.code = code

    @discord.ui.button(label="Check Bio & Verify", style=discord.ButtonStyle.green)
    async def check_bio(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://roblox.com{self.roblox_id}") as resp:
                if resp.status != 200:
                    return await interaction.response.send_message("❌ Could not reach Roblox. Try again.", ephemeral=True)
                data = await resp.json()
                bio = data.get("description", "")

        if self.code not in bio:
            return await interaction.response.send_message(f"❌ Code not found in your Roblox bio yet! Make sure `{self.code}` is saved in your About section.", ephemeral=True)

        supabase.table("verified_users").upsert({
            "discord_id": interaction.user.id,
            "roblox_id": self.roblox_id,
            "roblox_username": self.roblox_name
        }).execute()

        cfg = get_guild_config(interaction.guild_id)
        role_msg = ""
        if cfg.get("verified_role_id"):
            role = interaction.guild.get_role(cfg["verified_role_id"])
            if role:
                try:
                    await interaction.user.add_roles(role)
                    await interaction.user.edit(nick=self.roblox_name)
                    role_msg = f" and gave you **{role.name}**!"
                except discord.Forbidden:
                    role_msg = " (Move my bot role higher to auto-assign your verified role/nickname)."

        await interaction.response.edit_message(content=f"✅ Verified as **{self.roblox_name}**{role_msg}", embed=None, view=None)

class Verify(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="verify", description="Link your Roblox account to your Discord")
    async def verify(self, interaction: discord.Interaction, roblox_username: str):
        await interaction.response.defer(ephemeral=True)
        async with aiohttp.ClientSession() as session:
            payload = {"usernames": [roblox_username], "excludeBannedUsers": True}
            async with session.post("https://roblox.com", json=payload) as resp:
                data = await resp.json()
                if not data.get("data"):
                    return await interaction.followup.send("❌ Roblox username not found.", ephemeral=True)
                user_info = data["data"][0]
                r_id = user_info["id"]
                r_name = user_info["name"]

        code = " ".join(random.sample(WORDS, 4))
        embed = discord.Embed(
            title="🔗 Roblox Verification",
            description=f"1. Go to your **Roblox Profile > About (Bio)**.\n2. Paste this exact code anywhere in your bio:\n```{code}```\n3. Click **Check Bio & Verify** below.",
            color=discord.Color.blurple()
        )
        await interaction.followup.send(embed=embed, view=VerifyButton(r_id, r_name, code), ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(Verify(bot))
