import os
import discord
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()
supabase: Client = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))

def get_guild_config(guild_id: int) -> dict:
    res = supabase.table("guild_configs").select("*").eq("guild_id", guild_id).execute()
    if res.data:
        return res.data[0]
    supabase.table("guild_configs").insert({"guild_id": guild_id}).execute()
    return {"guild_id": guild_id}

def get_embed_color(cfg: dict, fallback: discord.Color = discord.Color.red()) -> discord.Color:
    hex_val = (cfg.get("embed_color") or "").lstrip("#")
    if len(hex_val) == 6:
        try:
            return discord.Color(int(hex_val, 16))
        except ValueError:
            pass
    return fallback

def has_allowed_role(member: discord.Member, allowed_role_ids: list) -> bool:
    if member.guild_permissions.administrator:
        return True
    if not allowed_role_ids:
        return member.guild_permissions.manage_guild
    member_role_ids = {str(r.id) for r in member.roles}
    return bool(member_role_ids & {str(rid) for rid in allowed_role_ids})

def get_member_limits(member: discord.Member, cfg: dict) -> dict:
    if member.guild_permissions.administrator:
        return {"can_kick": True, "max_mute": 40320, "max_ban": 36500}
    pmap = cfg.get("role_punishments") or {}
    limits = {"can_kick": False, "max_mute": 0, "max_ban": 0}
    for r in member.roles:
        rules = pmap.get(str(r.id), {})
        if rules.get("can_kick"):
            limits["can_kick"] = True
        limits["max_mute"] = max(limits["max_mute"], int(rules.get("max_mute", 0)))
        limits["max_ban"] = max(limits["max_ban"], int(rules.get("max_ban", 0)))
    return limits
