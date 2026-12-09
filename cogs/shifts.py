import aiohttp, discord
from discord import app_commands
from discord.ext import commands, tasks
from utils.db import supabase, get_guild_config
from utils.shift_ui import get_shift, make_shift_embed, close_shift, ShiftView

ERLC_BASE = "https://policeroleplay.community"

class Shifts(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.auto_end_loop.start()

    @app_commands.command(name="shift", description="Open your Start / Break / End shift panel")
    async def shift_cmd(self, itx: discord.Interaction):
        sh = get_shift(itx.guild_id, itx.user.id)
        await itx.response.send_message(embed=make_shift_embed(itx.user, sh), view=ShiftView(self.bot, itx.user.id, sh))

    @app_commands.command(name="shift_end", description="End your shift or a lower-ranked staff member's shift")
    async def shift_end_cmd(self, itx: discord.Interaction, member: discord.Member = None):
        target = member or itx.user
        if target.id != itx.user.id and not (itx.user.guild_permissions.manage_guild or itx.user.top_role > target.top_role):
            return await itx.response.send_message("❌ You must outrank that user to end their shift.", ephemeral=True)
        sh = get_shift(itx.guild_id, target.id)
        if not sh:
            return await itx.response.send_message("❌ No active shift found.", ephemeral=True)
        emb = await close_shift(self.bot, sh, f"Ended by {itx.user.display_name}")
        await itx.response.send_message(embed=emb)

    @tasks.loop(seconds=60)
    async def auto_end_loop(self):
        shifts = supabase.table("staff_shifts").select("*").eq("is_active", True).execute().data
        if not shifts:
            return
        async with aiohttp.ClientSession() as s:
            for sh in shifts:
                key = get_guild_config(sh["guild_id"]).get("erlc_api_key")
                if not key:
                    continue
                async with s.get(f"{ERLC_BASE}/server/players", headers={"Server-Key": key}) as r:
                    if r.status != 200:
                        continue
                    online = {int(p["Player"].split(":")[1]) for p in await r.json() if ":" in p.get("Player", "")}
                    ver = supabase.table("verified_users").select("roblox_id").eq("discord_id", sh["discord_id"]).execute().data
                    if ver and ver[0]["roblox_id"] not in online:
                        await close_shift(self.bot, sh, "Auto-ended (Left in-game ER:LC server)")

    @auto_end_loop.before_loop
    async def before_loop(self):
        await self.bot.wait_until_ready()

async def setup(bot: commands.Bot):
    await bot.add_cog(Shifts(bot))
