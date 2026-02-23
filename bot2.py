import discord
from discord.ext import commands
from discord.ui import View, Button
import random, json, asyncio
from datetime import datetime, timedelta, timezone
import os

# ===== BOT INIT =====
intents = discord.Intents.all()
bot = commands.Bot(command_prefix="!", intents=intents)

# ===== DATABASE JSON PERSISTENCE =====
DATA_FILE = "users.json"
try:
    with open(DATA_FILE,"r") as f:
        users = json.load(f)
except:
    users = {}

def get_user(user_id):
    if str(user_id) not in users:
        users[str(user_id)] = {
            "points": 0,
            "points_chat": 0,
            "points_voice": 0,
            "points_daily": 0,
            "inventory": {},
            "last_chat": None,
            "last_hunt": None,
            "join_voice": None,
            "last_daily": None,
            "daily_reminder_sent": False
        }
    return users[str(user_id)]

def save_data():
    with open(DATA_FILE,"w") as f:
        json.dump(users,f)

def parse_time(tstr):
    if tstr is None:
        return None
    dt = tstr
    if isinstance(tstr,str):
        dt = datetime.fromisoformat(tstr)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt

# ===== ATHS LOGO =====
ATHS_LOGO = "<:ATHS:1475592698852413642>"

# ===== HEWAN INDONESIA =====
hewan_indonesia = {
    "ayam": ("Common",0.3,"🐔"),
    "ikan": ("Common",0.25,"🐟"),
    "sapi": ("Uncommon",0.15,"🐄"),
    "kambing": ("Uncommon",0.1,"🐐"),
    "kuda": ("Rare",0.05,"🐎"),
    "ular": ("Rare",0.05,"🐍"),
    "bebek": ("Common",0.05,"🦆"),
    "komodo": ("Epic",0.01,"🦎")
}

rarity_prices = {
    "Common":10,
    "Uncommon":25,
    "Rare":50,
    "Epic":150
}

def hunt_hewan():
    hewan_list = list(hewan_indonesia.keys())
    probabilities = [v[1] for v in hewan_indonesia.values()]
    found_hewan = random.choices(hewan_list,weights=probabilities,k=1)[0]
    rarity = hewan_indonesia[found_hewan][0]
    return found_hewan, rarity

# ===== DAILY DM LOOP =====
async def daily_dm_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        now = datetime.now(timezone.utc)
        for user_id,data in users.items():
            last_daily = parse_time(data.get("last_daily"))
            reminder_sent = data.get("daily_reminder_sent",False)
            if last_daily and (now-last_daily)>=timedelta(hours=24) and not reminder_sent:
                try:
                    user_obj = await bot.fetch_user(int(user_id))
                    await user_obj.send("Daily sudah bisa di claim lagi! 🎉")
                    data["daily_reminder_sent"]=True
                    save_data()
                except: pass
        await asyncio.sleep(60)

# ===== ON_READY =====
@bot.event
async def on_ready():
    print("="*40)
    print("🌙 ECONOMY BOT READY")
    print(f"Bot Name       : {bot.user}")
    print(f"Bot ID         : {bot.user.id}")
    print(f"Command Prefix : !")
    print(f"Total Commands : {len(bot.commands)}")
    print("="*40)
    if not hasattr(bot, "loop_started"):
        asyncio.create_task(daily_dm_loop())
        bot.loop_started = True

# ===== ON_MESSAGE CHAT POINT =====
@bot.event
async def on_message(message):
    if message.author.bot: return
    user = get_user(message.author.id)
    now = datetime.now(timezone.utc)
    last_chat = parse_time(user["last_chat"])
    if not last_chat or (now-last_chat) > timedelta(seconds=60):
        user["points"] += 5
        user["points_chat"] += 5
        user["last_chat"] = now.isoformat()
        save_data()
    await bot.process_commands(message)

# ===== AFK VOICE =====
@bot.event
async def on_voice_state_update(member,before,after):
    user = get_user(member.id)
    now = datetime.now(timezone.utc)
    if after.channel and not before.channel:
        user["join_voice"] = now.isoformat()
        save_data()
    if before.channel and not after.channel and user["join_voice"]:
        join_time = parse_time(user["join_voice"])
        duration_minutes = int((now-join_time).total_seconds()//60)
        points_earned = duration_minutes*10
        user["points"] += points_earned
        user["points_voice"] += points_earned
        user["join_voice"] = None
        save_data()
        embed = discord.Embed(title="📊 AFK Voice Reward",
                              description=f"Kamu menerima {ATHS_LOGO} **{points_earned} ATHS POINT** dari AFK voice selama {duration_minutes} menit!",
                              color=0x6a0dad)
        embed.set_footer(text="AFTER HOURS Economy Bot")
        try: await member.send(embed=embed)
        except: pass

# ===== HUNT =====
@bot.command()
async def hunt(ctx):
    user = get_user(ctx.author.id)
    now = datetime.now(timezone.utc)
    last_hunt = parse_time(user["last_hunt"])
    if last_hunt and (now-last_hunt)<timedelta(seconds=10):
        remaining = 10-int((now-last_hunt).total_seconds())
        embed = discord.Embed(title="🐾 Hunt Cooldown",
                              description=f"Tunggu {remaining} detik sebelum hunt lagi!",
                              color=0x6a0dad)
        embed.set_footer(text="AFTER HOURS Economy Bot")
        await ctx.send(embed=embed)
        return
    found_hewan,rarity = hunt_hewan()
    if found_hewan not in user["inventory"]:
        user["inventory"][found_hewan] = {}
    user["inventory"][found_hewan][rarity] = user["inventory"][found_hewan].get(rarity,0)+1
    user["last_hunt"] = now.isoformat()
    save_data()
    hewan_emoji = hewan_indonesia[found_hewan][2]
    embed = discord.Embed(title="🐾 Hunt Result",
                          description=f"Kamu menemukan {hewan_emoji} **{found_hewan} ({rarity})**!",
                          color=0x6a0dad)
    embed.set_footer(text="AFTER HOURS Economy Bot")
    await ctx.send(embed=embed)

# ===== SELL =====
@bot.command()
async def sell(ctx, *args):
    user = get_user(ctx.author.id)
    if len(args)==0:
        await ctx.send("💰 Format salah! Gunakan `!sell <hewan> [rarity] [jumlah]`")
        return

    hewan_input = args[0].lower()
    amount = 1
    rarity = "Common"

    if len(args)==2:
        if args[1].isdigit():
            amount = int(args[1])
        else:
            rarity = args[1].capitalize()
    elif len(args)>=3:
        rarity = args[1].capitalize()
        if args[2].isdigit():
            amount = int(args[2])

    if hewan_input not in user["inventory"]:
        await ctx.send(f"❌ Kamu tidak punya hewan **{hewan_input}**!")
        return
    if rarity not in user["inventory"][hewan_input]:
        await ctx.send(f"❌ Kamu tidak punya hewan **{hewan_input} ({rarity})**!")
        return
    available = user["inventory"][hewan_input][rarity]
    if amount>available: amount=available

    reward = rarity_prices.get(rarity,0)*amount
    user["points"] += reward
    user["points_daily"] += reward
    user["inventory"][hewan_input][rarity] -= amount
    if user["inventory"][hewan_input][rarity]==0:
        del user["inventory"][hewan_input][rarity]
    if not user["inventory"][hewan_input]:
        del user["inventory"][hewan_input]
    save_data()

    hewan_emoji = hewan_indonesia.get(hewan_input,("", "", "❓"))[2]
    embed = discord.Embed(title="💰 Sell Success",
                          description=f"Kamu menjual {hewan_emoji} {amount}x **{hewan_input} ({rarity})** dan mendapat {ATHS_LOGO} **{reward} ATHS POINT**!",
                          color=0x6a0dad)
    embed.set_footer(text="AFTER HOURS Economy Bot")
    await ctx.send(embed=embed)

# ===== INVENTORY =====
@bot.command()
async def inventory(ctx):
    user = get_user(ctx.author.id)
    if not user["inventory"]:
        embed = discord.Embed(title="📦 Inventory",
                              description="Kamu belum menangkap hewan apapun! 🐾",
                              color=0x6a0dad)
        embed.set_footer(text="AFTER HOURS Economy Bot")
        await ctx.send(embed=embed)
        return

    embed = discord.Embed(title="📦 Inventory Hewanmu",
                          color=0x6a0dad)
    for hewan_name, rarities in user["inventory"].items():
        hewan_emoji = hewan_indonesia.get(hewan_name,("", "", "❓"))[2]
        line = ""
        for rarity, qty in rarities.items():
            line += f"**{rarity}**: {qty}\n"
        embed.add_field(name=f"{hewan_emoji} {hewan_name}", value=line, inline=False)
    embed.set_footer(text="AFTER HOURS Economy Bot")
    await ctx.send(embed=embed)

# ===== BALANCE =====
@bot.command()
async def balance(ctx):
    user = get_user(ctx.author.id)
    inv_text = ""
    for h,rarities in user["inventory"].items():
        for r,qty in rarities.items():
            inv_text += f"{h} ({r}): {qty}\n"
    inv_text = inv_text.strip() or "Tidak ada"
    embed = discord.Embed(title="📚 Collection / Balance",
                          description=f"**Poinmu:** {ATHS_LOGO} **{user['points']} ATHS POINT**\n**Inventory:**\n{inv_text}",
                          color=0x6a0dad)
    embed.set_footer(text="AFTER HOURS Economy Bot")
    await ctx.send(embed=embed)

# ===== DAILY COMMAND =====
class DailyReminder(View):
    def __init__(self, user_id):
        super().__init__(timeout=None)
        self.user_id = user_id
        button = Button(label="⏰ Ingatkan Saya", style=discord.ButtonStyle.blurple)
        button.callback = self.reminder
        self.add_item(button)

    async def reminder(self, interaction):
        try:
            await interaction.response.send_message("aku akan mengingatkanmu besok 👋, silahkan di tunggu 24 jam ya", ephemeral=True)
        except Exception as e:
            print(f"Gagal reminder: {e}")

@bot.command()
async def daily(ctx):
    user = get_user(ctx.author.id)
    now = datetime.now(timezone.utc)
    last_daily = parse_time(user["last_daily"])
    if last_daily and (now-last_daily)<timedelta(hours=24):
        remaining = timedelta(hours=24)-(now-last_daily)
        h,r = divmod(int(remaining.total_seconds()),3600)
        m,s = divmod(r,60)
        embed = discord.Embed(title="🎁 Daily Cooldown",
                              description=f"Tunggu {h} jam {m} menit {s} detik sebelum claim lagi!",
                              color=0x6a0dad)
        embed.set_footer(text="AFTER HOURS Economy Bot")
        view = DailyReminder(ctx.author.id)
        await ctx.send(embed=embed,view=view)
        return
    reward = random.randint(50,300)
    user["points"] += reward
    user["points_daily"] += reward
    user["last_daily"] = now.isoformat()
    user["daily_reminder_sent"] = False
    save_data()
    embed = discord.Embed(title="✅ Daily Claimed!",
                          description=f"Reward: {ATHS_LOGO} **{reward}**",
                          color=0x6a0dad)
    embed.set_footer(text="AFTER HOURS Economy Bot")
    view = DailyReminder(ctx.author.id)
    await ctx.send(embed=embed,view=view)

# ===== TOP POINT =====
@bot.command()
async def toppoint(ctx):
    sorted_users = sorted(users.items(),key=lambda x:x[1]["points"],reverse=True)
    embed = discord.Embed(title="🏆 Top Point Users",
                          description="Top 10 pengguna dengan poin terbanyak!",
                          color=0x6a0dad)
    rank_emojis = ["🥇","🥈","🥉"]
    star_emoji = "⭐"
    for i,(user_id,data) in enumerate(sorted_users[:10],start=1):
        try:
            member = await bot.fetch_user(int(user_id))
            mention = member.mention
            avatar = member.display_avatar.url
        except:
            mention = f"<@{user_id}>"
            avatar = None
        points_total = data.get("points",0)
        points_chat = data.get("points_chat",0)
        points_voice = data.get("points_voice",0)
        emoji = rank_emojis[i-1] if i<=3 else star_emoji
        field_text = f"💬 **Text**: {points_chat}\n🎙️ **Voice**: {points_voice}\n💸 **Total**: {ATHS_LOGO} **{points_total}**"
        embed.add_field(name=f"{emoji} Rank {i} - {mention}", value=field_text, inline=False)
        if avatar:
            embed.set_thumbnail(url=avatar)
    embed.set_footer(text="AFTER HOURS Economy Bot | Top Point Leaderboard")
    await ctx.send(embed=embed)

# ===== COMMANDS MENU =====
@bot.command(name="commands")
async def commands_menu(ctx):
    embed = discord.Embed(title="📜 Bot Commands",
                          description=(
                              "🐾 `!hunt` → Hunt hewan Indonesia (10 detik cd)\n"
                              "💰 `!sell <hewan> [rarity] [jumlah]` → Jual hewan untuk poin\n"
                              "📊 `!balance` → Cek poin & inventory\n"
                              "📦 `!inventory` → Cek semua hewan yang sudah ditangkap\n"
                              "🎁 `!daily` → Claim daily reward + tombol reminder ⏰\n"
                              "🏆 `!toppoint` → Tampilkan top point leaderboard\n"
                              "📜 `!commands` → Tampilkan daftar command ini"
                          ),
                          color=0x6a0dad)
    embed.set_footer(text="AFTER HOURS Economy Bot")
    await ctx.send(embed=embed)

# ===== BOT RUN =====
TOKEN = os.getenv("BOT2_TOKEN")
if not TOKEN:
    print("⚠️ BOT2_TOKEN tidak ditemukan! Silahkan set environment variable.")
else:
    bot.run(TOKEN)