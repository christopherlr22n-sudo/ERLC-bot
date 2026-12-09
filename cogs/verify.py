import discord
from discord import app_commands
from discord.ext import commands
from utils.db import supabase, get_guild_config

WEBSITE_URL = "https://onrender.com"

class Verify(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def apply_verified_role(self, member: discord.Member, roblox_name: str) -> str:
        cfg = get_guild_config(member.guild.id)
        if cfg.get("verified_role_id"):
            role = member.guild.get_role(cfg["verified_role_id"])
            if role:
                try:
                    await member.add_roles(role)
                    await member.edit(nick=roblox_name)
                    return f" and gave you **{role.name}**!"
                except discord.Forbidden:
                    return " (Move my bot role above the verified role to auto-assign roles/nicknames)."
        return "!"

    @app_commands.command(name="verify", description="Sync your Roblox account from our website")
    async def verify(self, interaction: discord.Interaction):
        res = supabase.table("verified_users").select("*").eq("discord_id", interaction.user.id).execute()
        if res.data:
            r_name = res.data[0]["roblox_username"]
            msg = await self.apply_verified_role(interaction.user, r_name)
            return await interaction.response.send_message(f"✅ You are verified as **{r_name}**{msg}", ephemeral=True)

        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="🔗 Link Roblox on Website", url=WEBSITE_URL))
        embed = discord.Embed(
            title="🔗 Link Your Roblox Account",
            description="1. Click **Link Roblox on Website** below and sign in with Discord.\n2. Enter your Roblox username & verify once.\n3. Come back and click `/verify` in any server using our bot!",
            color=discord.Color.blurple()
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        # Automatically verifies members as soon as they join if already linked on your website
        res = supabase.table("verified_users").select("*").eq("discord_id", member.id).execute()
        if res.data:
            await self.apply_verified_role(member, res.data[0]["roblox_username"])

async def setup(bot: commands.Bot):
    await bot.add_cog(Verify(bot))
