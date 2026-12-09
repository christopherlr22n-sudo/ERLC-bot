import time, discord
from datetime import timedelta
from discord import app_commands
from discord.ext import commands
from utils.db import get_guild_config, get_embed_color, get_member_limits

class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.spam_tracker = {}

    async def log_mod(self, guild: discord.Guild, cfg: dict, title: str, desc: str):
        ch = guild.get_channel(cfg.get("mod_log_channel_id") or 0)
        if ch:
            await ch.send(embed=discord.Embed(title=title, description=desc, color=get_embed_color(cfg)))

    @app_commands.command(name="warn", description="Warn a member")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warn(self, itx: discord.Interaction, member: discord.Member, reason: str):
        cfg = get_guild_config(itx.guild_id)
        await self.log_mod(itx.guild, cfg, "⚠️ Member Warned", f"**User:** {member.mention}\n**Mod:** {itx.user.mention}\n**Reason:** {reason}")
        await itx.response.send_message(f"⚠️ Warned {member.mention} | {reason}")

    @app_commands.command(name="mute", description="Timeout a member within your rank's max limit")
    async def mute(self, itx: discord.Interaction, member: discord.Member, minutes: int, reason: str):
        cfg = get_guild_config(itx.guild_id)
        lim = get_member_limits(itx.user, cfg)
        if lim["max_mute"] <= 0:
            return await itx.response.send_message("❌ Your rank cannot mute members.", ephemeral=True)
        if minutes > lim["max_mute"]:
            return await itx.response.send_message(f"❌ Your rank's max mute limit is **{lim['max_mute']} minutes**.", ephemeral=True)
        await member.timeout(timedelta(minutes=minutes), reason=reason)
        await self.log_mod(itx.guild, cfg, "🔇 Member Muted", f"**User:** {member.mention}\n**Duration:** {minutes}m\n**Mod:** {itx.user.mention}\n**Reason:** {reason}")
        await itx.response.send_message(f"🔇 Muted {member.mention} for **{minutes}m** | {reason}")

    @app_commands.command(name="kick", description="Kick a member if permitted by your rank")
    async def kick(self, itx: discord.Interaction, member: discord.Member, reason: str):
        cfg = get_guild_config(itx.guild_id)
        if not get_member_limits(itx.user, cfg)["can_kick"]:
            return await itx.response.send_message("❌ Your rank is not allowed to kick members.", ephemeral=True)
        await member.kick(reason=reason)
        await self.log_mod(itx.guild, cfg, "👢 Member Kicked", f"**User:** {member}\n**Mod:** {itx.user.mention}\n**Reason:** {reason}")
        await itx.response.send_message(f"👢 Kicked **{member}** | {reason}")

    @app_commands.command(name="ban", description="Ban a member within your rank's max day limit")
    async def ban(self, itx: discord.Interaction, member: discord.Member, days: int, reason: str):
        cfg = get_guild_config(itx.guild_id)
        lim = get_member_limits(itx.user, cfg)
        if lim["max_ban"] <= 0:
            return await itx.response.send_message("❌ Your rank cannot ban members.", ephemeral=True)
        if days > lim["max_ban"]:
            return await itx.response.send_message(f"❌ Your rank's max ban duration is **{lim['max_ban']} days**.", ephemeral=True)
        await member.ban(reason=f"[{days}d] {reason}")
        await self.log_mod(itx.guild, cfg, "🔨 Member Banned", f"**User:** {member}\n**Duration:** {days} days\n**Mod:** {itx.user.mention}\n**Reason:** {reason}")
        await itx.response.send_message(f"🔨 Banned **{member}** for **{days} days** | {reason}")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        cfg = get_guild_config(member.guild.id)
        ch = member.guild.get_channel(cfg.get("welcome_channel_id") or 0)
        if ch:
            txt = (cfg.get("welcome_message") or "Welcome {user} to {server}!").replace("{user}", member.mention).replace("{server}", member.guild.name).replace("{member_count}", str(member.guild.member_count))
            await ch.send(embed=discord.Embed(title="👋 Welcome!", description=txt, color=get_embed_color(cfg)))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild or message.author.guild_permissions.manage_messages:
            return
        cfg = get_guild_config(message.guild.id)
        if cfg.get("automod_anti_invite") and ("discord.gg/" in message.content.lower() or "https://discord.com" in message.content.lower()):
            try: await message.delete()
            except: pass
            return await message.channel.send(f"🚫 {message.author.mention}, invite links are blocked here.", delete_after=5)
        if cfg.get("automod_anti_spam"):
            now = time.time()
            times = [t for t in self.spam_tracker.get(message.author.id, []) if now - t < 5] + [now]
            self.spam_tracker[message.author.id] = times
            if len(times) >= 5:
                try: await message.delete()
                except: pass

async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))
