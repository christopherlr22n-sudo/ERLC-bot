import discord
from discord import app_commands
from discord.ext import commands
from utils.db import supabase, get_guild_config, get_embed_color

VERIFY_PAGE = "https://" + "https://onrender.com" + "/verify"

class Verify(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def apply_verified(self, member: discord.Member, r_name: str) -> str:
        cfg = get_guild_config(member.guild.id)
        role = member.guild.get_role(cfg.get("verified_role_id") or 0)
        if role:
            try:
                await member.add_roles(role)
                await member.edit(nick=r_name)
                return f" and gave you **{role.name}**!"
            except discord.Forbidden:
                return " (Move my bot role above the verified role to auto-assign roles/nicknames)."
        return "!"

    @app_commands.command(name="verify", description="Sync your Roblox account from our website")
    async def verify(self, itx: discord.Interaction):
        res = supabase.table("verified_users").select("*").eq("discord_id", itx.user.id).execute()
        if res.data:
            r_name = res.data[0]["roblox_username"]
            msg = await self.apply_verified(itx.user, r_name)
            return await itx.response.send_message(f"✅ Verified as **{r_name}**{msg}", ephemeral=True)

        cfg = get_guild_config(itx.guild_id)
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="🔗 Link Roblox on Website", url=VERIFY_PAGE))
        emb = discord.Embed(title="🔗 Link Your Roblox Account", description="1. Click **Link Roblox on Website** below.\n2. Enter your Roblox username & save.\n3. Run `/verify` here again!", color=get_embed_color(cfg))
        await itx.response.send_message(embed=emb, view=view, ephemeral=True)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        res = supabase.table("verified_users").select("*").eq("discord_id", member.id).execute()
        if res.data:
            await self.apply_verified(member, res.data[0]["roblox_username"])

async def setup(bot: commands.Bot):
    await bot.add_cog(Verify(bot))
