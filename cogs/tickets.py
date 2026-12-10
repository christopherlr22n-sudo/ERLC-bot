import asyncio, discord
from discord import app_commands
from discord.ext import commands
from utils.db import supabase, get_guild_config, get_embed_color, can_run_command

class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🙋 Claim Ticket", style=discord.ButtonStyle.green, custom_id="gsrp_claim_tkt")
    async def claim_tkt(self, itx: discord.Interaction, button: discord.ui.Button):
        button.disabled = True
        button.label = f"Claimed by {itx.user.display_name}"
        await itx.response.edit_message(view=self)
        await itx.channel.send(f"✅ {itx.user.mention} has claimed this ticket!")

    @discord.ui.button(label="🔒 Close Ticket", style=discord.ButtonStyle.red, custom_id="gsrp_close_tkt")
    async def close_tkt(self, itx: discord.Interaction, button: discord.ui.Button):
        await itx.response.send_message("🔒 Saving transcript & closing in 5s...")
        lines = [f"{m.author.name}: {m.content}" async for m in itx.channel.history(limit=60, oldest_first=True)]
        supabase.table("ticket_transcripts").insert({"guild_id": itx.guild_id, "ticket_name": itx.channel.name, "opened_by": itx.channel.topic or "Member", "closed_by": itx.user.name, "transcript": "\n".join(lines)}).execute()
        await asyncio.sleep(5)
        await itx.channel.delete()

class MultiTicketPanelView(discord.ui.View):
    def __init__(self, buttons_data: list = None):
        super().__init__(timeout=None)
        st_map = {"blurple": discord.ButtonStyle.blurple, "gray": discord.ButtonStyle.gray, "green": discord.ButtonStyle.green, "red": discord.ButtonStyle.red}
        for i in range(4):
            b = buttons_data[i] if (buttons_data and i < len(buttons_data)) else {"id": str(i), "label": f"Ticket {i+1}", "color": "blurple"}
            if buttons_data and i >= len(buttons_data): continue
            btn = discord.ui.Button(label=b["label"], style=st_map.get(b.get("color"), discord.ButtonStyle.blurple), custom_id=f"gsrp_tkt_{b['id']}")
            btn.callback = self.make_callback(str(b["id"]))
            self.add_item(btn)

    def make_callback(self, btn_id: str):
        async def callback(itx: discord.Interaction):
            cfg = get_guild_config(itx.guild_id)
            panel = (supabase.table("ticket_panels").select("*").eq("guild_id", itx.guild_id).execute().data or [{}])[0]
            btn_cfg = next((b for b in (panel.get("buttons") or []) if str(b.get("id")) == btn_id), {})
            cat = itx.guild.get_channel(cfg.get("ticket_category_id") or 0)
            overwrites = {itx.guild.default_role: discord.PermissionOverwrite(view_channel=False), itx.user: discord.PermissionOverwrite(view_channel=True, send_messages=True), itx.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True)}
            ping_txt = itx.user.mention
            if btn_cfg.get("role_id") and str(btn_cfg["role_id"]).isdigit():
                r = itx.guild.get_role(int(btn_cfg["role_id"]))
                if r: overwrites[r] = discord.PermissionOverwrite(view_channel=True, send_messages=True); ping_txt += f" {r.mention}"
            ch = await itx.guild.create_text_channel(name=f"ticket-{itx.user.name}", category=cat, topic=itx.user.name, overwrites=overwrites)
            emb = discord.Embed(title=f"🎫 {btn_cfg.get('label', 'Support Ticket')}", description=btn_cfg.get("welcome") or "Staff will be with you shortly!", color=get_embed_color(cfg))
            await ch.send(content=ping_txt, embed=emb, view=TicketControlView())
            await itx.response.send_message(f"✅ Opened {ch.mention}", ephemeral=True)
        return callback

class Tickets(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.bot.add_view(MultiTicketPanelView())
        self.bot.add_view(TicketControlView())

    @app_commands.command(name="ticketpanel", description="Deploy your configured multi-button ticket panel")
    async def ticketpanel(self, itx: discord.Interaction):
        cfg = get_guild_config(itx.guild_id)
        ok, err = can_run_command(itx.user, cfg, "ticketpanel")
        if not ok: return await itx.response.send_message(err, ephemeral=True)
        panel = (supabase.table("ticket_panels").select("*").eq("guild_id", itx.guild_id).execute().data or [{}])[0]
        btns = panel.get("buttons") or [{"id": "0", "label": "📩 Open Support Ticket", "color": "blurple"}]
        emb = discord.Embed(title=panel.get("title") or "📩 Server Support", description=panel.get("description") or "Click below to open a ticket.", color=get_embed_color(cfg))
        await itx.channel.send(embed=emb, view=MultiTicketPanelView(btns))
        await itx.response.send_message("✅ Ticket panel deployed!", ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(Tickets(bot))

