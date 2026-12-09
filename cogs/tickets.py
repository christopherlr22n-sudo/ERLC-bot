import asyncio, discord
from discord import app_commands
from discord.ext import commands
from utils.db import supabase, get_guild_config, get_embed_color

class CloseTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Close Ticket", style=discord.ButtonStyle.red, custom_id="erlc_close_ticket")
    async def close_ticket(self, itx: discord.Interaction, button: discord.ui.Button):
        await itx.response.send_message("🔒 Saving transcript & closing in 5 seconds...")
        lines = []
        async for m in itx.channel.history(limit=50, oldest_first=True):
            lines.append(f"{m.author.name}: {m.content}")
        supabase.table("ticket_transcripts").insert({
            "guild_id": itx.guild_id,
            "ticket_name": itx.channel.name,
            "opened_by": itx.channel.topic or "Member",
            "closed_by": itx.user.name,
            "transcript": "\n".join(lines)
        }).execute()
        await asyncio.sleep(5)
        await itx.channel.delete()

class OpenTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📩 Open Support Ticket", style=discord.ButtonStyle.blurple, custom_id="erlc_open_ticket")
    async def open_ticket(self, itx: discord.Interaction, button: discord.ui.Button):
        cfg = get_guild_config(itx.guild_id)
        cat = itx.guild.get_channel(cfg.get("ticket_category_id") or 0)
        overwrites = {
            itx.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            itx.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            itx.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True)
        }
        for rid in (cfg.get("ticket_roles") or []):
            role = itx.guild.get_role(int(rid))
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        ch = await itx.guild.create_text_channel(name=f"ticket-{itx.user.name}", category=cat, topic=itx.user.name, overwrites=overwrites)
        emb = discord.Embed(title="🎫 Support Ticket", description=f"Welcome {itx.user.mention}! Staff have been notified.", color=get_embed_color(cfg))
        await ch.send(content=itx.user.mention, embed=emb, view=CloseTicketView())
        await itx.response.send_message(f"✅ Created {ch.mention}", ephemeral=True)

class Tickets(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.bot.add_view(OpenTicketView())
        self.bot.add_view(CloseTicketView())

    @app_commands.command(name="ticketpanel", description="Post the support ticket panel")
    @app_commands.checks.has_permissions(administrator=True)
    async def ticketpanel(self, itx: discord.Interaction):
        cfg = get_guild_config(itx.guild_id)
        emb = discord.Embed(title="📩 Server Support & Reports", description="Click below to open a private support ticket.", color=get_embed_color(cfg))
        await itx.channel.send(embed=emb, view=OpenTicketView())
        await itx.response.send_message("✅ Ticket panel posted!", ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(Tickets(bot))
