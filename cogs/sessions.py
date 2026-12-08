import discord
from discord import app_commands
from discord.ext import commands, tasks
import aiohttp
from utils.db import supabase, get_guild_config

ERLC_BASE = "https://policeroleplay.community"

class Sessions(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.live_player_loop.start()

    def cog_unload(self):
        self.live_player_loop.cancel()

    async def send_erlc_command(self, api_key: str, command: str) -> bool:
        if not api_key:
            return False
        headers = {"Server-Key": api_key, "Content-Type": "application/json"}
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{ERLC_BASE}/server/command", json={"command": command}, headers=headers) as resp:
                return resp.status == 200

    @app_commands.command(name="ssu", description="Announce a Server Startup in Discord & In-Game")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ssu(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        cfg = get_guild_config(interaction.guild_id)
        
        channel = interaction.guild.get_channel(cfg.get("ssu_channel_id")) or interaction.channel
        role_ping = f"<@&{cfg['ssu_role_id']}>" if cfg.get("ssu_role_id") else "@here"

        embed = discord.Embed(
            title="🟢 Server Startup (SSU)",
            description="Our ER:LC server is now **ONLINE**! Join up and follow all server rules.",
            color=discord.Color.green()
        )
        embed.set_footer(text=f"Hosted by {interaction.user.display_name}")

        await channel.send(content=role_ping, embed=embed)
        in_game = await self.send_erlc_command(cfg.get("erlc_api_key"), ":h SERVER STARTUP! Staff are now active in-game.")
        
        status_msg = "SSU posted" + (" & sent in-game hint!" if in_game else " (Add your ER:LC API key on the dashboard for in-game sync).")
        await interaction.followup.send(status_msg, ephemeral=True)

    @app_commands.command(name="ssd", description="Announce a Server Shutdown in Discord & In-Game")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ssd(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        cfg = get_guild_config(interaction.guild_id)
        channel = interaction.guild.get_channel(cfg.get("ssu_channel_id")) or interaction.channel

        embed = discord.Embed(
            title="🔴 Server Shutdown (SSD)",
            description="Our ER:LC server is now **SHUTTING DOWN**. Thank you for roleplaying with us!",
            color=discord.Color.red()
        )
        await channel.send(embed=embed)
        await self.send_erlc_command(cfg.get("erlc_api_key"), ":h SERVER SHUTDOWN! Thank you for playing.")
        await interaction.followup.send("SSD posted!", ephemeral=True)

    @tasks.loop(minutes=2)
    async def live_player_loop(self):
        res = supabase.table("guild_configs").select("guild_id, erlc_api_key, live_count_channel_id").execute()
        async with aiohttp.ClientSession() as session:
            for row in res.data:
                if not row.get("erlc_api_key") or not row.get("live_count_channel_id"):
                    continue
                channel = self.bot.get_channel(row["live_count_channel_id"])
                if not channel:
                    continue
                headers = {"Server-Key": row["erlc_api_key"]}
                async with session.get(f"{ERLC_BASE}/server", headers=headers) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        count = data.get("CurrentPlayers", 0)
                        max_p = data.get("MaxPlayers", 40)
                        try:
                            await channel.edit(name=f"🟢 Players: {count}/{max_p}")
                        except discord.HTTPException:
                            pass

    @live_player_loop.before_loop
    async def before_loop(self):
        await self.bot.wait_until_ready()

async def setup(bot: commands.Bot):
    await bot.add_cog(Sessions(bot))
