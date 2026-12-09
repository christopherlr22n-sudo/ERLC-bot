import discord
from datetime import datetime, timezone
from utils.db import supabase, get_guild_config

def fmt_time(secs: int) -> str:
    secs = max(0, int(secs))
    h, m, s = secs // 3600, (secs % 3600) // 60, secs % 60
    return f"{h}h {m}m {s}s" if h else f"{m}m {s}s"

def get_shift(gid: int, uid: int):
    r = supabase.table("staff_shifts").select("*").eq("guild_id", gid).eq("discord_id", uid).eq("is_active", True).execute()
    return r.data[0] if r.data else None

def make_shift_embed(user: discord.abc.User, sh: dict | None) -> discord.Embed:
    if not sh:
        return discord.Embed(
            title="⏱️ Staff Shift Panel",
            description=f"**Staff:** {user.mention}\n**Status:** 🔴 Off Duty\nClick **Start** to clock in.",
            color=discord.Color.red()
        )
    now = datetime.now(timezone.utc)
    start = datetime.fromisoformat(sh["start_time"].replace("Z", "+00:00"))
    b_secs = sh.get("total_break_seconds") or 0

    if sh.get("on_break") and sh.get("break_start"):
        b_start = datetime.fromisoformat(sh["break_start"].replace("Z", "+00:00"))
        active = int((b_start - start).total_seconds()) - b_secs
        status, color = f"🟡 On Break (<t:{int(b_start.timestamp())}:R>)", discord.Color.gold()
    else:
        active = int((now - start).total_seconds()) - b_secs
        status, color = f"🟢 On Duty (<t:{int(start.timestamp())}:R>)", discord.Color.green()

    emb = discord.Embed(title="⏱️ Staff Shift Panel", color=color)
    emb.add_field(name="Staff", value=user.mention)
    emb.add_field(name="Status", value=status)
    emb.add_field(name="Active Time", value=f"**{fmt_time(active)}**")
    emb.set_footer(text="Auto-ends if you leave the ER:LC game server")
    return emb

async def close_shift(bot: discord.Client, sh: dict, reason: str) -> discord.Embed:
    now = datetime.now(timezone.utc)
    start = datetime.fromisoformat(sh["start_time"].replace("Z", "+00:00"))
    b_secs = sh.get("total_break_seconds") or 0
    if sh.get("on_break") and sh.get("break_start"):
        b_secs += int((now - datetime.fromisoformat(sh["break_start"].replace("Z", "+00:00"))).total_seconds())
    active = max(0, int((now - start).total_seconds()) - b_secs)

    supabase.table("staff_shifts").update({
        "end_time": now.isoformat(), "is_active": False, "on_break": False, "total_break_seconds": b_secs
    }).eq("id", sh["id"]).execute()

    emb = discord.Embed(title="✅ Shift Ended", color=discord.Color.orange())
    emb.add_field(name="Staff", value=f"<@{sh['discord_id']}>")
    emb.add_field(name="Active Time", value=f"**{fmt_time(active)}**")
    emb.add_field(name="Break Time", value=fmt_time(b_secs))
    emb.add_field(name="Reason", value=reason, inline=False)

    cfg = get_guild_config(sh["guild_id"])
    ch = bot.get_channel(cfg.get("shift_log_channel_id") or 0)
    if ch:
        await ch.send(embed=emb)
    return emb

class ShiftView(discord.ui.View):
    def __init__(self, bot: discord.Client, uid: int, sh: dict | None):
        super().__init__(timeout=None)
        self.bot = bot
        self.uid = uid
        self.sync_buttons(sh)

    def sync_buttons(self, sh: dict | None):
        active = sh is not None
        on_b = sh.get("on_break", False) if sh else False
        self.children[0].disabled = active
        self.children[1].disabled = not active
        self.children[1].label = "Resume" if on_b else "Break"
        self.children[2].disabled = not active

    @discord.ui.button(label="Start", style=discord.ButtonStyle.green)
    async def start_btn(self, itx: discord.Interaction, btn: discord.ui.Button):
        if itx.user.id != self.uid:
            return await itx.response.send_message("❌ Not your panel!", ephemeral=True)
        sh = get_shift(itx.guild_id, self.uid) or supabase.table("staff_shifts").insert({
            "guild_id": itx.guild_id, "discord_id": self.uid, "start_time": datetime.now(timezone.utc).isoformat()
        }).execute().data[0]
        self.sync_buttons(sh)
        await itx.response.edit_message(embed=make_shift_embed(itx.user, sh), view=self)

    @discord.ui.button(label="Break", style=discord.ButtonStyle.secondary)
    async def break_btn(self, itx: discord.Interaction, btn: discord.ui.Button):
        if itx.user.id != self.uid:
            return await itx.response.send_message("❌ Not your panel!", ephemeral=True)
        sh = get_shift(itx.guild_id, self.uid)
        if not sh:
            return
        now = datetime.now(timezone.utc)
        if not sh.get("on_break"):
            sh = supabase.table("staff_shifts").update({"on_break": True, "break_start": now.isoformat()}).eq("id", sh["id"]).execute().data[0]
        else:
            added = int((now - datetime.fromisoformat(sh["break_start"].replace("Z", "+00:00"))).total_seconds())
            sh = supabase.table("staff_shifts").update({"on_break": False, "break_start": None, "total_break_seconds": (sh.get("total_break_seconds") or 0) + added}).eq("id", sh["id"]).execute().data[0]
        self.sync_buttons(sh)
        await itx.response.edit_message(embed=make_shift_embed(itx.user, sh), view=self)

    @discord.ui.button(label="End", style=discord.ButtonStyle.red)
    async def end_btn(self, itx: discord.Interaction, btn: discord.ui.Button):
        if itx.user.id != self.uid:
            return await itx.response.send_message("❌ Not your panel!", ephemeral=True)
        sh = get_shift(itx.guild_id, self.uid)
        if not sh:
            return
        emb = await close_shift(self.bot, sh, f"Ended by {itx.user.display_name}")
        self.sync_buttons(None)
        await itx.response.edit_message(embed=emb, view=self)
