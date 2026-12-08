import os
from supabase import create_client, Client

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

def get_guild_config(guild_id: int) -> dict:
    res = supabase.table("guild_configs").select("*").eq("guild_id", guild_id).execute()
    if res.data:
        return res.data[0]
    new_cfg = {"guild_id": guild_id}
    supabase.table("guild_configs").insert(new_cfg).execute()
    return new_cfg
