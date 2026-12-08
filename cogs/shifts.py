import discord
from discord import app_commands
from discord.ext import commands, tasks
from datetime import datetime, timezone
import aiohttp
from utils.db import supabase, get_guild_config

ERLC_BASE = "https://policeroleplay.community"

def format_duration(total_seconds: int) -> str:
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"

class Shifts(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.auto_end_check.start()

    def cog_unload(self):
        self.auto_end_check.cancel()

    async def end_user_shift(self, shift_row: dict, reason: str):
        now = datetime.now(timezone.utc)
        start = datetime.fromisoformat(shift_row["start_time"].replace("Z", "+00:00"))
        total_secs = int((now - start).total_seconds())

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
                embed.add_field(name="Duration", value=format_duration(total_secs), inline=True)
                embed.add_field(name="Started", value=f"<t:{int(start.timestamp())}:t>", inline=True)
                embed.add_field(name="End Reason", value=reason, inline=False)
                await log_ch.send(embed=embed)

    @app_commands.command(name="shift_start", description="Clock in for your staff shift")
    async def shift_start(self, interaction: discord.Interaction):
        active = supabase.table("staff_shifts").select("*").eq("guild_id", interaction.guild_id).eq("discord_id", interaction.user.id).eq("is_active", True).execute()
        if active.data:
            return await interaction.response.send_message("❌ You already have an active shift running!", ephemeral=True)

        now = datetime.now(timezone.utc)
        supabase.table("staff_shifts").insert({
            "guild_id": interaction.guild_id,
            "discord_id": interaction.user.id,
            "start_time": now.isoformat()
        }).execute()
        await interaction.response.send_message(
            f"✅ **Shift Started** at <t:{int(now.timestamp())}:t> (<t:{int(now.timestamp())}:R>)!\nYour shift will automatically end if you leave the in-game server.",
            ephemeral=True
        )

    @app_commands.command(name="shift_end", description="Clock out of your staff shift")
    async def shift_end(self, interaction: discord.Interaction):
        active = supabase.table("staff_shifts").select("*").eq("guild_id", interaction.guild_id).eq("discord_id", interaction.user.id).eq("is_active", True).execute()
        if not active.data:
            return await interaction.response.send_message("❌ You do not have an active shift.", ephemeral=True)

        start = datetime.fromisoformat(active.data[0]["start_time"].replace("Z", "+00:00"))
        secs = int((datetime.now(timezone.utc) - start).total_seconds())
        await self.end_user_shift(active.data[0], "Manual clock-out")
        await interaction.response.send_message(f"✅ **Shift Ended!** Total time logged: **{format_duration(secs)}**.", ephemeral=True)

    @app_commands.command(name="shift_status", description="Check your active shift timer and total logged time")
    async def shift_status(self, interaction: discord.Interaction, member: discord.Member = None):
        target = member or interaction.user
        res = supabase.table("staff_shifts").select("*").eq("guild_id", interaction.guild_id).eq("discord_id", target.id).execute()
        
        total_secs = 0
        active_start = None
        now = datetime.now(timezone.utc)

        for row in res.data:
            start = datetime.fromisoformat(row["start_time"].replace("Z", "+00:00"))
            if row["is_active"]:
                active_start = start
                total_secs += int((now - start).total_seconds())
            elif row.get("end_time"):
                end = datetime.fromisoformat(row["end_time"].replace("Z", "+00:00"))
                total_secs += int((end - start).total_seconds())

        embed = discord.Embed(title=f"⏱️ Shift Stats — {target.display_name}", color=discord.Color.blurple())
        if active_start:
            embed.add_field(name="Current Status", value=f"🟢 **On Duty** (Started <t:{int(active_start.timestamp())}:R>)", inline=False)
        else:
            embed.add_field(name="Current Status", value="🔴 **Off Duty**", inline=False)
        embed.add_field(name="Total Shift Time", value=f"**{format_duration(total_secs)}** ({len(res.data)} shifts)", inline=False)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="shift_leaderboard", description="View top staff members by total shift time")
    async def shift_leaderboard(self, interaction: discord.Interaction):
        res = supabase.table("staff_shifts").select("*").eq("guild_id", interaction.guild_id).execute()
        totals = {}
        now = datetime.now(timezone.utc)

        for row in res.data:
            start = datetime.fromisoformat(row["start_time"].replace("Z", "+00:00"))
            end = now if row["is_active"] else datetime.fromisoformat(row["end_time"].replace("Z", "+00:00"))
            totals[row["discord_id"]] = totals.get(row["discord_id"], 0) + int((end - start).total_seconds())

        sorted_staff = sorted(totals.items(), key=lambda x: x[1], reverse=True)[:10]
        if not sorted_staff:
            return await interaction.response.send_message("No shifts logged in this server yet.", ephemeral=True)

        lines = [f"**{i+1}.** <@{uid}> — **{format_duration(secs)}**" for i, (uid, secs) in enumerate(sorted_staff)]
        embed = discord.Embed(title="🏆 Staff Shift Leaderboard", description="\n".join(lines), color=discord.Color.gold())
        await interaction.response.send_message(embed=embed)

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
