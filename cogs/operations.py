import discord
from discord import app_commands
from discord.ext import commands
from utils.db import supabase, get_guild_config, get_embed_color, can_run_command, send_command_output

class Operations(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.afk_users = {}
        self.temp_vcs = set()

    @app_commands.command(name="bolo", description="Post an active in-game BOLO")
    async def bolo(self, itx: discord.Interaction, suspect: str, vehicle: str, plate: str, charges: str):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "bolo")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        await itx.response.defer()
        supabase.table("active_bolos").insert({"guild_id": itx.guild_id, "suspect": suspect, "vehicle": vehicle, "plate": plate, "charges": charges, "posted_by": itx.user.display_name}).execute()
        emb = discord.Embed(title="🚨 ACTIVE BOLO", description=f"**Suspect:** {suspect}\n**Vehicle:** {vehicle} (`{plate}`)\n**Charges:** {charges}", color=get_embed_color(cfg))
        await send_command_output(itx, cfg, "bolo", emb)

    @app_commands.command(name="loa", description="Submit a Leave of Absence request")
    async def loa(self, itx: discord.Interaction, start_date: str, end_date: str, reason: str):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "loa")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        await itx.response.defer(ephemeral=True)
        supabase.table("loa_requests").insert({"guild_id": itx.guild_id, "discord_id": itx.user.id, "staff_name": itx.user.display_name, "start_date": start_date, "end_date": end_date, "reason": reason}).execute()
        await itx.followup.send(f"🏖️ LOA submitted for **{start_date} → {end_date}**!", ephemeral=True)

    @app_commands.command(name="strike", description="Issue an official staff strike")
    async def strike(self, itx: discord.Interaction, member: discord.Member, reason: str):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "strike")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        await itx.response.defer()
        supabase.table("staff_records").insert({"guild_id": itx.guild_id, "discord_id": member.id, "staff_name": member.display_name, "record_type": "Strike", "details": reason, "issued_by": itx.user.display_name}).execute()
        emb = discord.Embed(title="⚠️ Staff Strike Issued", description=f"**Staff:** {member.mention}\n**By:** {itx.user.mention}\n**Reason:** {reason}", color=get_embed_color(cfg))
        await send_command_output(itx, cfg, "strike", emb)

    @app_commands.command(name="promote", description="Announce a staff promotion")
    async def promote(self, itx: discord.Interaction, member: discord.Member, new_rank: discord.Role, reason: str):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "promote")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        await itx.response.defer()
        await member.add_roles(new_rank)
        supabase.table("staff_records").insert({"guild_id": itx.guild_id, "discord_id": member.id, "staff_name": member.display_name, "record_type": "Promotion", "details": f"Promoted to {new_rank.name}: {reason}", "issued_by": itx.user.display_name}).execute()
        emb = discord.Embed(title="🎖️ Staff Promotion", description=f"Congratulations {member.mention} on being promoted to {new_rank.mention}!\n**Reason:** {reason}", color=discord.Color.gold())
        await send_command_output(itx, cfg, "promote", emb)

    @app_commands.command(name="suggest", description="Submit a server suggestion")
    async def suggest(self, itx: discord.Interaction, idea: str):
        cfg = get_guild_config(itx.guild_id)
        await itx.response.defer()
        supabase.table("server_suggestions").insert({"guild_id": itx.guild_id, "author_name": itx.user.display_name, "content": idea}).execute()
        emb = discord.Embed(title="💡 New Suggestion", description=idea, color=get_embed_color(cfg))
        emb.set_footer(text=f"Submitted by {itx.user.display_name}")
        await send_command_output(itx, cfg, "suggest", emb)

    @app_commands.command(name="afk", description="Set your AFK status")
    async def afk(self, itx: discord.Interaction, reason: str = "AFK"):
        self.afk_users[itx.user.id] = reason
        await itx.response.send_message(f"💤 Set AFK: **{reason}**", ephemeral=True)

    @app_commands.command(name="lockdown", description="Toggle emergency channel lockdown")
    async def lockdown(self, itx: discord.Interaction, locked: bool):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "lockdown")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        await itx.channel.set_permissions(itx.guild.default_role, send_messages=not locked)
        await itx.response.send_message(f"🚨 Channel lockdown **{'ENABLED' if locked else 'DISABLED'}**.")

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild: return
        if msg.author.id in self.afk_users:
            del self.afk_users[msg.author.id]
            await msg.channel.send(f"👋 Welcome back {msg.author.mention}, removed AFK!", delete_after=4)
        for m in msg.mentions:
            if m.id in self.afk_users:
                await msg.channel.send(f"💤 **{m.display_name}** is AFK: {self.afk_users[m.id]}", delete_after=6)
        cmds = supabase.table("custom_commands").select("*").eq("guild_id", msg.guild.id).execute().data
        for c in cmds:
            if msg.content.strip().lower() == c["trigger_word"].lower():
                await msg.channel.send(embed=discord.Embed(description=c["response_text"], color=discord.Color.red()))
        st = supabase.table("sticky_messages").select("*").eq("channel_id", msg.channel.id).execute().data
        if st:
            if st[0].get("last_message_id"):
                try: old = await msg.channel.fetch_message(st[0]["last_message_id"]); await old.delete()
                except: pass
            sent = await msg.channel.send(embed=discord.Embed(description=st[0]["content"], color=discord.Color.dark_gray()))
            supabase.table("sticky_messages").update({"last_message_id": sent.id}).eq("channel_id", msg.channel.id).execute()

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        cfg = get_guild_config(member.guild.id)
        if after.channel and after.channel.id == cfg.get("temp_vc_creator_id"):
            vc = await member.guild.create_voice_channel(name=f"🚓 {member.display_name}'s Patrol", category=after.channel.category)
            self.temp_vcs.add(vc.id)
            await member.move_to(vc)
        if before.channel and before.channel.id in self.temp_vcs and len(before.channel.members) == 0:
            self.temp_vcs.discard(before.channel.id)
            try: await before.channel.delete()
            except: pass

async def setup(bot: commands.Bot):
    await bot.add_cog(Operations(bot))
