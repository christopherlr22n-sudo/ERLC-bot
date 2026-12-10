import time, discord
from datetime import timedelta
from discord import app_commands
from discord.ext import commands
from utils.db import supabase, get_guild_config, get_embed_color, can_run_command, send_command_output

class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.spam_tracker = {}

    def get_limits(self, member: discord.Member, cfg: dict) -> dict:
        if member.guild_permissions.administrator:
            return {"can_kick": True, "max_mute": 40320, "max_ban": 36500}
        pmap = cfg.get("role_punishments") or {}
        lim = {"can_kick": False, "max_mute": 0, "max_ban": 0}
        for r in member.roles:
            rules = pmap.get(str(r.id), {})
            if rules.get("can_kick"): lim["can_kick"] = True
            lim["max_mute"] = max(lim["max_mute"], int(rules.get("max_mute", 0)))
            lim["max_ban"] = max(lim["max_ban"], int(rules.get("max_ban", 0)))
        return lim

    async def save_and_send(self, itx: discord.Interaction, cfg: dict, cmd: str, member: discord.Member, dur: str, reason: str, title: str):
        supabase.table("mod_cases").insert({"guild_id": itx.guild_id, "target_id": member.id, "target_name": str(member), "mod_id": itx.user.id, "mod_name": str(itx.user), "action_type": cmd.upper(), "duration": dur, "reason": reason}).execute()
        emb = discord.Embed(title=title, description=f"**User:** {member.mention}\n**Duration:** {dur}\n**Mod:** {itx.user.mention}\n**Reason:** {reason}", color=get_embed_color(cfg))
        log_ch = itx.guild.get_channel(cfg.get("mod_log_channel_id") or 0)
        if log_ch: await log_ch.send(embed=emb)
        await send_command_output(itx, cfg, cmd, emb)

    @app_commands.command(name="warn", description="Warn a member")
    async def warn(self, itx: discord.Interaction, member: discord.Member, reason: str):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "warn")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        await itx.response.defer()
        await self.save_and_send(itx, cfg, "warn", member, "N/A", reason, "⚠️ Member Warned")

    @app_commands.command(name="mute", description="Timeout a member within your rank's max limit")
    async def mute(self, itx: discord.Interaction, member: discord.Member, minutes: int, reason: str):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "mute")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        lim = self.get_limits(itx.user, cfg)
        if lim["max_mute"] <= 0 or minutes > lim["max_mute"]:
            return await itx.response.send_message(f"❌ Your rank's max mute limit is **{lim['max_mute']} minutes**.", ephemeral=True)
        await itx.response.defer()
        await member.timeout(timedelta(minutes=minutes), reason=reason)
        await self.save_and_send(itx, cfg, "mute", member, f"{minutes}m", reason, "🔇 Member Muted")

    @app_commands.command(name="kick", description="Kick a member if permitted by your rank")
    async def kick(self, itx: discord.Interaction, member: discord.Member, reason: str):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "kick")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        if not self.get_limits(itx.user, cfg)["can_kick"]:
            return await itx.response.send_message("❌ Your rank is not allowed to kick members.", ephemeral=True)
        await itx.response.defer()
        await member.kick(reason=reason)
        await self.save_and_send(itx, cfg, "kick", member, "Permanent", reason, "👢 Member Kicked")

    @app_commands.command(name="ban", description="Ban a member within your rank's max day limit")
    async def ban(self, itx: discord.Interaction, member: discord.Member, days: int, reason: str):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "ban")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        lim = self.get_limits(itx.user, cfg)
        if lim["max_ban"] <= 0 or days > lim["max_ban"]:
            return await itx.response.send_message(f"❌ Your rank's max ban limit is **{lim['max_ban']} days**.", ephemeral=True)
        await itx.response.defer()
        await member.ban(reason=f"[{days}d] {reason}")
        await self.save_and_send(itx, cfg, "ban", member, f"{days} days", reason, "🔨 Member Banned")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        cfg = get_guild_config(member.guild.id)
        ch = member.guild.get_channel(cfg.get("welcome_channel_id") or 0)
        if ch:
            txt = (cfg.get("welcome_message") or "Welcome {user} to {server}!").replace("{user}", member.mention).replace("{server}", member.guild.name).replace("{member_count}", str(member.guild.member_count))
            await ch.send(embed=discord.Embed(title="👋 Welcome!", description=txt, color=get_embed_color(cfg)))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild or message.author.guild_permissions.manage_messages: return
        cfg = get_guild_config(message.guild.id)
        if cfg.get("automod_anti_invite") and ("discord.gg/" in message.content.lower() or "https://discord.com" in message.content.lower()):
            try: await message.delete()
            except: pass
            return await message.channel.send(f"🚫 {message.author.mention}, invite links are blocked.", delete_after=5)
        if cfg.get("automod_anti_spam"):
            now = time.time()
            times = [t for t in self.spam_tracker.get(message.author.id, []) if now - t < 5] + [now]
            self.spam_tracker[message.author.id] = times
            if len(times) >= 5:
                try: await message.delete()
                except: pass

async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))
