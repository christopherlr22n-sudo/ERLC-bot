from datetime import timedelta
import discord
from discord import app_commands
from discord.ext import commands
from utils.db import get_guild_config

class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def send_mod_log(self, guild: discord.Guild, action: str, target: discord.Member, mod: discord.Member, reason: str):
        cfg = get_guild_config(guild.id)
        if cfg.get("mod_log_channel_id"):
            ch = guild.get_channel(cfg["mod_log_channel_id"])
            if ch:
                embed = discord.Embed(title=f"🛡️ Mod Action: {action}", color=discord.Color.red())
                embed.add_field(name="User", value=f"{target.mention} (`{target.id}`)", inline=True)
                embed.add_field(name="Moderator", value=mod.mention, inline=True)
                embed.add_field(name="Reason", value=reason, inline=False)
                await ch.send(embed=embed)

    @app_commands.command(name="warn", description="Warn a server member")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        await self.send_mod_log(interaction.guild, "Warn", member, interaction.user, reason)
        await interaction.response.send_message(f"⚠️ Warned {member.mention} | **Reason:** {reason}")

    @app_commands.command(name="mute", description="Timeout a member for X minutes")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def mute(self, interaction: discord.Interaction, member: discord.Member, minutes: int, reason: str = "No reason provided"):
        await member.timeout(timedelta(minutes=minutes), reason=reason)
        await self.send_mod_log(interaction.guild, f"Mute ({minutes}m)", member, interaction.user, reason)
        await interaction.response.send_message(f"🔇 Muted {member.mention} for **{minutes}m** | **Reason:** {reason}")

    @app_commands.command(name="kick", description="Kick a member from the server")
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        await member.kick(reason=reason)
        await self.send_mod_log(interaction.guild, "Kick", member, interaction.user, reason)
        await interaction.response.send_message(f"👢 Kicked {member.mention} | **Reason:** {reason}")

    @app_commands.command(name="ban", description="Ban a member from the server")
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        await member.ban(reason=reason)
        await self.send_mod_log(interaction.guild, "Ban", member, interaction.user, reason)
        await interaction.response.send_message(f"🔨 Banned {member.mention} | **Reason:** {reason}")

    @app_commands.command(name="purge", description="Delete recent messages in this channel")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def purge(self, interaction: discord.Interaction, amount: int):
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=min(amount, 100))
        await interaction.followup.send(f"🧹 Deleted **{len(deleted)}** messages.", ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))
