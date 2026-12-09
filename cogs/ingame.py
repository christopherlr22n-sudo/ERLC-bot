import aiohttp, discord
from discord import app_commands
from discord.ext import commands
from utils.db import supabase, get_guild_config, get_embed_color, has_allowed_role

ERLC_API = "https://" + "api.policeroleplay.community" + "/v1"

class InGame(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="in-game", description="See who is currently in the ER:LC server (All or Staff Only)")
    @app_commands.choices(filter=[
        app_commands.Choice(name="All Players", value="all"),
        app_commands.Choice(name="Staff Only", value="staff")
    ])
    async def ingame_cmd(self, itx: discord.Interaction, filter: str = "all"):
        cfg = get_guild_config(itx.guild_id)
        if cfg.get("ingame_cmd_locked") and not has_allowed_role(itx.user, cfg.get("staff_roles") or []):
            return await itx.response.send_message("🔒 `/in-game` is currently locked to Staff only.", ephemeral=True)

        api_key = cfg.get("erlc_api_key")
        if not api_key:
            return await itx.response.send_message("❌ ER:LC API Key is not configured on the website yet.", ephemeral=True)

        await itx.response.defer()
        async with aiohttp.ClientSession() as s:
            async with s.get(ERLC_API + "/server/players", headers={"Server-Key": api_key}) as r:
                if r.status != 200:
                    return await itx.followup.send(f"❌ Could not reach ER:LC server (Status {r.status}).")
                players = await r.json()

        if not players:
            return await itx.followup.send(embed=discord.Embed(title="🎮 In-Game Players (0)", description="The ER:LC server is currently empty.", color=get_embed_color(cfg)))

        # Map Roblox IDs -> Discord IDs from Supabase
        ver_rows = supabase.table("verified_users").select("discord_id, roblox_id").execute().data
        rbx_to_disc = {int(v["roblox_id"]): int(v["discord_id"]) for v in ver_rows}
        staff_role_ids = {str(rid) for rid in (cfg.get("staff_roles") or [])}

        lines = []
        for p in players:
            raw = p.get("Player", "")
            if ":" not in raw:
                continue
            r_name, r_id_str = raw.split(":", 1)
            r_id = int(r_id_str)
            team = p.get("Team", "Civilian")
            perm = p.get("Permission", "Normal")
            did = rbx_to_disc.get(r_id)

            member = itx.guild.get_member(did) if did else None
            is_staff = bool(member and ({str(r.id) for r in member.roles} & staff_role_ids)) or perm in ("Server Moderator", "Server Administrator", "Server Owner")

            if filter == "staff" and not is_staff:
                continue

            mention = f" — <@{did}>" if did else " *(Unlinked)*"
            badge = "🛡️ " if is_staff else ""
            lines.append(f"{badge}**{r_name}** (`{team}`){mention}")

        title = f"🛡️ In-Game Staff ({len(lines)})" if filter == "staff" else f"🎮 In-Game Players ({len(lines)}/{len(players)})"
        desc = "\n".join(lines) if lines else "No staff members are currently in-game."
        emb = discord.Embed(title=title, description=desc[:4000], color=get_embed_color(cfg))
        await itx.followup.send(content=" ".join([f"<@{rbx_to_disc[int(p['Player'].split(':')[1])]}>" for p in players if ":" in p.get("Player", "") and int(p["Player"].split(":")[1]) in rbx_to_disc])[:1900] or None, embed=emb)

async def setup(bot: commands.Bot):
    await bot.add_cog(InGame(bot))
