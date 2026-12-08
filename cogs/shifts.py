import discord
from discord import app_commands
from discord.ext import commands, tasks
from datetime import datetime, timezone
import aiohttp
from utils.db import supabase, get_guild_config

ERLC_BASE = "https://policeroleplay.community"

def format_duration(total_seconds: int) -> str:
    total_seconds = max(0, int(total_seconds))
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60
    if hours > 0:
        return f"{hours}h {minutes}m {seconds}s"
    return f"{minutes}m {seconds}s"

def get_active_shift(guild_id: int, discord_id: int):
    res = supabase.table("staff_shifts").select("*").eq("guild_id", guild_id).eq("discord_id", discord_id).eq("is_active", True).execute()
    return res.data[0] if res.data else None

def build_shift_embed(user: discord.abc.User, shift: dict | None) -> discord.Embed:
    now = datetime.now(timezone.utc)
    if not shift:
        embed = discord.Embed(
            title="⏱️ Staff Shift Panel",
            description=f"**Staff:** {user.mention}\n**Status:** 🔴 Off Duty\n**Active Time:** `0m 0s`\n\nClick **Start** below to clock in.",
            color=discord.Color.red()
        )
        return embed

    start = datetime.fromisoformat(shift["start_time"].replace("Z", "+00:00"))
    break_secs = shift.get("total_break_seconds") or 0

    if shift.get("on_break") and shift.get("break_start"):
        b_start = datetime.fromisoformat(shift["break_start"].replace("Z", "+00:00"))
        current_break = int((now - b_start).total_seconds())
        active_secs = int((b_start - start).total_seconds()) - break_secs
        status_text = f"🟡 **On Break** (Started <t:{int(b_start.timestamp())}:R>)"
        color = discord.Color.gold()
        break_display = format_duration(break_secs + current_break)
    else:
        active_secs = int((now - start).total_seconds()) - break_secs
        status_text = f"🟢 **On Duty** (Started <t:{int(start.timestamp())}:R>)"
        color = discord.Color.green()
        break_display = format_duration(break_secs)

    embed = discord.Embed(title="⏱️ Staff Shift Panel", color=color)
    embed.add_field(name="Staff Member", value=user.mention, inline=True)
    embed.add_field(name="Status", value=status_text, inline=True)
    embed.add_field(name="Active Shift Time", value=f"**{format_duration(active_secs)}**", inline=True)
    embed.add_field(name="Break Time", value=break_display, inline=True)
    embed.add_field(name="Clocked In At", value=f"<t:{int(start.timestamp())}:t>", inline=True)
    embed.set_footer(text="Auto-ends if you leave the ER:LC game server")
    return embed

class ShiftControlView(discord.ui.View):
    def __init__(self, owner_id: int, shift: dict | None):
        super().__init__(timeout=None)
        self.owner_id = owner_id
        self.update_buttons(shift)

    def update_buttons(self, shift: dict | None):
        is_active = shift is not None
        on_break = shift.get("on_break", False) if shift else False

        self.start_btn.disabled = is_active
        self.break_btn.disabled = not is_active
        self.break_btn.label = "Resume" if on_break else "Break"
        self.break_btn.style = discord.ButtonStyle.blurple if on_break else discord.ButtonStyle.secondary
        self.end_btn.disabled = not is_active

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("❌ This shift panel belongs to someone else. Run `/shift` to open your own!", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Start", style=discord.ButtonStyle.green, custom_id="shift_btn_start")
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        existing = get_active_shift(interaction.guild_id, interaction.user.id)
        if existing:
            self.update_buttons(existing)
            return await interaction.response.edit_message(embed=build_shift_embed(interaction.user, existing), view=self)

        now = datetime.now(timezone.utc)
        res = supabase.table("staff_shifts").insert({
            "guild_id": interaction.guild_id,
            "discord_id": interaction.user.id,
            "start_time": now.isoformat(),
            "on_break": False,
            "total_break_seconds": 0
        }).execute()
        shift = res.data[0]
        self.update_buttons(shift)
        await interaction.response.edit_message(embed=build_shift_embed(interaction.user, shift), view=self)

    @discord.ui.button(label="Break", style=discord.ButtonStyle.secondary, custom_id="shift_btn_break")
    async def break_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        shift = get_active_shift(interaction.guild_id, interaction.user.id)
        if not shift:
            self.update_buttons(None)
            return await interaction.response.edit_message(embed=build_shift_embed(interaction.user, None), view=self)

        now = datetime.now(timezone.utc)
        if not shift.get("on_break"):
            res = supabase.table("staff_shifts").update({
                "on_break": True,
                "break_start": now.isoformat()
            }).eq("id", shift["id"]).execute()
        else:
            b_start = datetime.fromisoformat(shift["break_start"].replace("Z", "+00:00"))
            added_break = int((now - b_start).total_seconds())
            new_total_break = (shift.get("total_break_seconds") or 0) + added_break
            res = supabase.table("staff_shifts").update({
                "on_break": False,
                "break_start": None,
                "total_break_seconds": new_total_break
            }).eq("id", shift["id"]).execute()

        updated = res.data[0]
        self.update_buttons(updated)
        await interaction.response.edit_message(embed=build_shift_embed(interaction.user, updated), view=self)

    @discord.ui.button(label="End", style=discord.ButtonStyle.red, custom_id="shift_btn_end")
    async def end_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        shift = get_active_shift(interaction.guild_id, interaction.user.id)
        if not shift:
            self.update_buttons(None)
            return await interaction.response.edit_message(embed=build_shift_embed(interaction.user, None), view=self)

        cog: Shifts = interaction.client.get_cog("Shifts")
        summary_embed = await cog.end_user_shift(shift, f"Ended by {interaction.user.display_name}")
        self.update_buttons(None)
        await interaction.response.edit_message(embed=summary_embed, view=self)

class Shifts(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.auto_end_check.start()

    def cog_unload(self):
        self.auto_end_check.cancel()

    async def end_user_shift(self, shift_row: dict, reason: str) -> discord.Embed:
        now = datetime.now(timezone.utc)
        start = datetime.fromisoformat(shift_row["start_time"].replace("Z", "+00:00"))
        break_secs = shift_row.get("total_break_seconds") or 0

        if shift_row.get("on_break") and shift_row.get("break_start"):
            b_start = datetime.fromisoformat(shift_row["break_start"].replace("Z", "+00:00"))
            break_secs += int((now - b_start).total_seconds())

        active_secs = max(0, int((now - start).total_seconds()) - break_secs)

        supabase.table("staff_shifts").update({
            "end_time": now.isoformat(),
            "is_active": False,
            "on_break": False,
            "total_break_seconds": break_secs
        }).eq("id", shift_row["id"]).execute()

        embed = discord.Embed(title="✅ Shift Completed & Logged", color=discord.Color.orange())
        embed.add_field(name="Staff Member", value=f"<@{shift_row['discord_id']}>", inline=True)
        embed.add_field(name="Active Time", value=f"**{format_duration(active_secs)}**", inline=True)
        embed.add_field(name="Break Time", value=format_duration(break_secs), inline=True)
        embed.add_field(name="Ended Reason", value=reason, inline=False)

        cfg = get_guild_config(shift_row["guild_id"])
        guild = self.bot.get_guild(shift_row["guild_id"])
        if guild and cfg.get("shift_log_channel_id"):
            log_ch = guild.get_channel(cfg["shift_log_channel_id"])
            if log_ch:
                await log_ch.send(embed=embed)
        return embed

    @app_commands.command(name="shift", description="Open your interactive Start / Break / End shift panel")
    async def shift_panel(self, interaction: discord.Interaction):
        shift = get_active_shift(interaction.guild_id, interaction.user.id)
        view = ShiftControlView(interaction.user.id, shift)
        await interaction.response.send_message(embed=build_shift_embed(interaction.user, shift), view=view)

    @app_commands.command(name="shift_end", description="End your own shift or end a lower-ranked staff member's shift")
    async def shift_end(self, interaction: discord.Interaction, member: discord.Member = None):
        target = member or interaction.user

        if target.id != interaction.user.id:
            is_admin = interaction.user.guild_permissions.manage_guild or interaction.user.guild_permissions.administrator
            higher_role = interaction.user.top_role > target.top_role
            if not (is_admin or higher_role):
                return await interaction.response.send_message("❌ You must be a higher rank than that user (or have Manage Server) to end their shift.", ephemeral=True)

        shift = get_active_shift(interaction.guild_id, target.id)
        if not shift:
            return await interaction.response.send_message(f"❌ {target.mention} does not have an active shift.", ephemeral=True)

        reason = "Manual `/shift_end`" if target.id == interaction.user.id else f"Force-ended by {interaction.user.display_name}"
              summary_embed = await self.end_user_shift(shift, reason)
        await interaction.response.send_message(embed=summary_embed)

    @app_commands.command(name="shift_leaderboard", description="View top staff members by active shift time")
    async def shift_leaderboard(self, interaction: discord.Interaction):
        res = supabase.table("staff_shifts").select("*").eq("guild_id", interaction.guild_id).execute()
        totals = {}
        now = datetime.now(timezone.utc)

        for row in res.data:
            start = datetime.fromisoformat(row["start_time"].replace("Z", "+00:00"))
            end = now if row["is_active"] else datetime.fromisoformat(row["end_time"].replace("Z", "+00:00"))
            b_secs = row.get("total_break_seconds") or 0
            active = max(0, int((end - start).total_seconds()) - b_secs)
            totals[row["discord_id"]] = totals.get(row["discord_id"], 0) + active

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
