import discord
from discord import app_commands
from discord.ext import commands, tasks
from datetime import datetime, timezone
import aiohttp
from utils.db import supabase, get_guild_config

ERLC_BASE = "https://policeroleplay.community"

class Shifts(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.auto_end_check.start()

    def cog_unload(self):
        self.auto_end_check.cancel()

    async def end_user_shift(self, shift_row: dict, reason: str):
        now = datetime.now(timezone.utc)
        start = datetime.fromisoformat(shift_row["start_time"].replace("Z", "+00:00"))
        duration = now - start
        mins = int(duration.total_seconds() // 60)

        supabase.table("staff_shifts").update({
            "end_time": now.isoformat(),
            "is_active": False
        }).eq("id", shift_row["id"]).execute()

        cfg = get_guild_config(shift_row["guild_id"])
        guild = self.bot.get_guild(shift_row["guild_id"])
        if guild and cfg.get("shift_log_channel_id"):
            log_ch = guild.get_channel(cfg["shift_log_channel_id"])
            if log_ch:
                embed = discord.Embed(title="⏱️ Staff Shift Ended", color=discord.Color.orange())
                embed.add_field(name="Staff Member", value=f"<@{shift_row['discord_id']}>", inline=True)
                embed.add_field(name="Duration", value=f"{mins} minutes", inline=True)
                embed.add_field(name="End Reason", value=reason, inline=False)
                await log_ch.send(embed=embed)

    @app_commands.command(name="shift_start", description="Clock in for your staff shift")
    async def shift_start(self, interaction: discord.Interaction):
        active = supabase.table("staff_shifts").select("*").eq("guild_id", interaction.guild_id).eq("discord_id", interaction.user.id).eq("is_active", True).execute()
        if active.data:
            return await interaction.response.send_message("❌ You already have an active shift running!", ephemeral=True)

        supabase.table("staff_shifts").insert({
            "guild_id": interaction.guild_id,
            "discord_id": interaction.user.id
        }).execute()
        await interaction.response.send_message("✅ **Shift Started!** Your shift will automatically end if you leave the in-game server.", ephemeral=True)

    @app_commands.command(name="shift_end", description="Clock out of your staff shift")
    async def shift_end(self, interaction: discord.Interaction):
        active = supabase.table("staff_shifts").select("*").eq("guild_id", interaction.guild_id).eq("discord_id", interaction.user.id).eq("is_active", True).execute()
        if not active.data:
            return await interaction.response.send_message("❌ You do not have an active shift.", ephemeral=True)

        await self.end_user_shift(active.data[0], "Manual clock-out")
        await interaction.response.send_message("✅ **Shift Ended** and logged!", ephemeral=True)

    @tasks.loop(seconds=60)
    async def auto_end_check(self):
        active_shifts = supabase.table("staff_shifts").select("*").eq("is_active", True).execute()
        if not active_shifts.data:
            return

        guilds = {}
        for s in active_shifts.data:
            guilds.setdefault(s["guild_id"], []).append(s)

        async with aiohttp.ClientSession() as session:
            for guild_id, shifts in guilds.items():
                cfg = get_guild_config(guild_id)
                api_key = cfg.get("erlc_api_key")
                if not api_key:
                    continue

                headers = {"Server-Key": api_key}
                async with session.get(f"{ERLC_BASE}/server/players", headers=headers) as resp:
                    if resp.status != 200:
                        continue
                    players = await resp.json()
                    online_roblox_ids = {int(p["Player"].split(":")[1]) for p in players if ":" in p.get("Player", "")}

                    for shift in shifts:
                        ver = supabase.table("verified_users").select("roblox_id").eq("discord_id", shift["discord_id"]).execute()
                        if ver.data:
                            r_id = ver.data[0]["roblox_id"]
                            if r_id not in online_roblox_ids:
                                await self.end_user_shift(shift, "Auto-ended (Left in-game ER:LC server)")

    @auto_end_check.before_loop
    async def before_check(self):
        await self.bot.wait_until_ready()

async def setup(bot: commands.Bot):
    await bot.add_cog(Shifts(bot))
