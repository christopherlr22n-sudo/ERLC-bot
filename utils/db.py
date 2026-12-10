import os, time
import discord
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()
supabase: Client = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))
_cooldowns = {}

def get_guild_config(guild_id: int) -> dict:
    res = supabase.table("guild_configs").select("*").eq("guild_id", guild_id).execute()
    if res.data:
        return res.data[0]
    supabase.table("guild_configs").insert({"guild_id": guild_id}).execute()
    return {"guild_id": guild_id}

def get_embed_color(cfg: dict, fallback: discord.Color = discord.Color.red()) -> discord.Color:
    hex_val = (cfg.get("embed_color") or "").lstrip("#")
    if len(hex_val) == 6:
        try: return discord.Color(int(hex_val, 16))
        except ValueError: pass
    return fallback

def can_run_command(member: discord.Member, cfg: dict, cmd_name: str) -> tuple[bool, str]:
    if member.guild_permissions.administrator:
        return True, ""
    cmap = (cfg.get("command_configs") or {}).get(cmd_name, {})
    pmap = cfg.get("role_punishments") or {}
    staff_roles = {str(r) for r in (cfg.get("staff_roles") or [])}
    m_roles = {str(r.id) for r in member.roles}

    if cmap.get("locked") and not (m_roles & staff_roles):
        return False, f"🔒 `/{cmd_name}` is locked to Staff only."

    any_role_configured = any(pmap.get(rid, {}).get("commands") for rid in pmap)
    if any_role_configured:
        allowed = set()
        for rid in m_roles:
            allowed.update(pmap.get(rid, {}).get("commands", []))
        if cmd_name not in allowed:
            return False, f"❌ Your rank does not have permission to run `/{cmd_name}`."

    cd = int(cmap.get("cooldown", 0))
    if cd > 0:
        key = (member.guild.id, member.id, cmd_name)
        rem = cd - (time.time() - _cooldowns.get(key, 0))
        if rem > 0:
            return False, f"⏳ Wait **{int(rem)}s** before using `/{cmd_name}` again."
        _cooldowns[key] = time.time()
    return True, ""

async def send_command_output(itx: discord.Interaction, cfg: dict, cmd_name: str, embed: discord.Embed, content: str = None):
    cmap = (cfg.get("command_configs") or {}).get(cmd_name, {})
    if cmap.get("custom_note"):
        embed.add_field(name="Note", value=cmap["custom_note"], inline=False)
    redir_id = cmap.get("redirect_channel")
    target_ch = itx.guild.get_channel(int(redir_id)) if redir_id and str(redir_id).isdigit() else None
    if target_ch and target_ch.id != itx.channel_id:
        await target_ch.send(content=content, embed=embed)
        return await itx.followup.send(f"✅ Redirected output to {target_ch.mention}!", ephemeral=True)
    await itx.followup.send(content=content, embed=embed)
