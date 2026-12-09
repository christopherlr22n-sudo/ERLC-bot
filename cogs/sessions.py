import aiohttp, discord
from discord import app_commands
from discord.ext import commands, tasks
from utils.db import supabase, get_guild_config, get_embed_color, has_allowed_role

ERLC_API = "https://" + "api.policeroleplay.community" + "/v1"

class SSU(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.update_player_counts.start()

    async def send_erlc_cmd(self, api_key: str, cmd: str) -> bool:
        if not api_key: return False
        async with aiohttp.ClientSession() as s:
            async with s.post(ERLC_API + "/server/command", json={"command": cmd}, headers={"Server-Key": api_key}) as r:
                return r.status == 200

    @app_commands.command(name="ssu", description="Start the ER:LC server session")
    async def ssu(self, itx: discord.Interaction):
        cfg = get_guild_config(itx.guild_id)
        if not has_allowed_role(itx.user, cfg.get("ssu_roles") or []):
            return await itx.response.send_message("❌ Your rank is not authorized on the website to run `/ssu`.", ephemeral=True)
        await itx.response.defer(ephemeral=True)
        ch = itx.guild.get_channel(cfg.get("ssu_channel_id") or 0) or itx.channel
        ping = f"<@&{cfg['ssu_role_id']}>" if cfg.get("ssu_role_id") else "@here"
        msg = cfg.get("ssu_message") or "Our ER:LC server is now **ONLINE**! Join up now."
        emb = discord.Embed(title="🟢 Server Startup (SSU)", description=msg, color=discord.Color.green())
        emb.set_footer(text=f"Hosted by {itx.user.display_name}")
        await ch.send(content=ping, embed=emb)
        await self.send_erlc_cmd(cfg.get("erlc_api_key"), ":h SERVER STARTUP! Staff are active in-game.")
        await itx.followup.send("✅ SSU posted!", ephemeral=True)

    @app_commands.command(name="ssd", description="Shut down the ER:LC server session")
    async def ssd(self, itx: discord.Interaction):
        cfg = get_guild_config(itx.guild_id)
        if not has_allowed_role(itx.user, cfg.get("ssu_roles") or []):
            return await itx.response.send_message("❌ Your rank is not authorized on the website to run `/ssd`.", ephemeral=True)
        await itx.response.defer(ephemeral=True)
        ch = itx.guild.get_channel(cfg.get("ssu_channel_id") or 0) or itx.channel
        msg = cfg.get("ssd_message") or "Our ER:LC server is now **SHUTTING DOWN**. Thanks for playing!"
        emb = discord.Embed(title="🔴 Server Shutdown (SSD)", description=msg, color=get_embed_color(cfg, discord.Color.red()))
        emb.set_footer(text=f"Ended by {itx.user.display_name}")
        await ch.send(embed=emb)
        await self.send_erlc_cmd(cfg.get("erlc_api_key"), ":h SERVER SHUTDOWN! Thanks for playing.")
        await itx.followup.send("✅ SSD posted!", ephemeral=True)

    @tasks.loop(seconds=60)
    async def update_player_counts(self):
        cfgs = supabase.table("guild_configs").select("guild_id, erlc_api_key, live_count_channel_id").execute().data
        async with aiohttp.ClientSession() as s:
            for c in cfgs:
                if not c.get("erlc_api_key") or not c.get("live_count_channel_id"): continue
                async with s.get(ERLC_API + "/server", headers={"Server-Key": c["erlc_api_key"]}) as r:
                    if r.status == 200:
                        d = await r.json()
                        ch = self.bot.get_channel(c["live_count_channel_id"])
                        if ch:
                            try: await ch.edit(name=f"🟢 Players: {d.get('CurrentPlayers', 0)}/{d.get('MaxPlayers', 40)}")
                            except: pass

    @update_player_counts.before_loop
    async def before_counts(self):
        await self.bot.wait_until_ready()

async def setup(bot: commands.Bot):
    await bot.add_cog(SSU(bot))
