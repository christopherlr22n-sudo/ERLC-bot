import aiohttp, discord
from discord import app_commands
from discord.ext import commands, tasks
from utils.db import supabase, get_guild_config, get_embed_color, can_run_command, send_command_output

ERLC_API = "https://" + "api.policeroleplay.community" + "/v1"

class VoteView(discord.ui.View):
    def __init__(self, goal: int, host_name: str):
        super().__init__(timeout=3600)
        self.goal, self.host_name, self.voters = goal, host_name, set()

    @discord.ui.button(label="Vote for SSU (0)", style=discord.ButtonStyle.green, emoji="✅")
    async def vote_btn(self, itx: discord.Interaction, button: discord.ui.Button):
        if itx.user.id in self.voters: self.voters.remove(itx.user.id)
        else: self.voters.add(itx.user.id)
        button.label = f"Vote for SSU ({len(self.voters)}/{self.goal})"
        if len(self.voters) >= self.goal:
            button.disabled = True
            await itx.response.edit_message(content=f"🎉 **Vote Goal Reached ({len(self.voters)}/{self.goal})!** Staff can now run `/ssu`!", view=self)
        else:
            await itx.response.edit_message(view=self)

class SSU(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.update_loop.start()

    def fmt_vars(self, txt: str, itx: discord.Interaction) -> str:
        return (txt or "").replace("{host}", itx.user.mention).replace("{server}", itx.guild.name)

    @app_commands.command(name="ssu", description="Start the ER:LC server session")
    async def ssu(self, itx: discord.Interaction):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "ssu")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        await itx.response.defer(ephemeral=True)
        ch = itx.guild.get_channel(cfg.get("ssu_channel_id") or 0) or itx.channel
        ping = f"<@&{cfg['ssu_role_id']}>" if cfg.get("ssu_role_id") else "@here"
        emb = discord.Embed(title=cfg.get("ssu_title") or "🟢 Server Startup (SSU)", description=self.fmt_vars(cfg.get("ssu_message") or "Server is now ONLINE!", itx), color=discord.Color.green())
        if cfg.get("ssu_footer"): emb.set_footer(text=cfg["ssu_footer"])
        if cfg.get("ssu_banner_url"): emb.set_image(url=cfg["ssu_banner_url"])
        await ch.send(content=ping, embed=emb)
        await itx.followup.send("✅ SSU posted!", ephemeral=True)

    @app_commands.command(name="ssd", description="Shut down the ER:LC server session")
    async def ssd(self, itx: discord.Interaction):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "ssd")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        await itx.response.defer(ephemeral=True)
        ch = itx.guild.get_channel(cfg.get("ssu_channel_id") or 0) or itx.channel
        emb = discord.Embed(title=cfg.get("ssd_title") or "🔴 Server Shutdown (SSD)", description=self.fmt_vars(cfg.get("ssd_message") or "Server is now SHUTTING DOWN.", itx), color=get_embed_color(cfg))
        if cfg.get("ssd_footer"): emb.set_footer(text=cfg["ssd_footer"])
        if cfg.get("ssd_banner_url"): emb.set_image(url=cfg["ssd_banner_url"])
        await ch.send(embed=emb)
        await itx.followup.send("✅ SSD posted!", ephemeral=True)

    @app_commands.command(name="sessionvote", description="Start a server startup vote")
    async def sessionvote(self, itx: discord.Interaction):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "sessionvote")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        await itx.response.defer()
        goal = int(cfg.get("ssu_vote_goal") or 8)
        emb = discord.Embed(title="🗳️ Session Startup Vote", description=f"{itx.user.mention} is hosting a session vote! We need **{goal} votes** to start up.", color=get_embed_color(cfg))
        await itx.followup.send(embed=emb, view=VoteView(goal, itx.user.display_name))

    @tasks.loop(seconds=60)
    async def update_loop(self):
        cfgs = supabase.table("guild_configs").select("*").execute().data
        if cfgs and cfgs[0].get("bot_status_text"):
            await self.bot.change_presence(activity=discord.Game(name=cfgs[0]["bot_status_text"]))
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

    @update_loop.before_loop
    async def before_loop(self):
        await self.bot.wait_until_ready()

async def setup(bot: commands.Bot):
    await bot.add_cog(SSU(bot))
