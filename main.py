import os
import threading
import requests
import asyncio
import random
from flask import Flask, render_template, request, redirect
import discord
from discord.ext import commands
from dotenv import load_dotenv
import firebase_admin
from firebase_admin import credentials, firestore

# .envの読み込み
load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("GUILD_ID"))
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
REDIRECT_URI = "http://localhost:5000/callback"

allowed_users_env = os.getenv("ALLOWED_USERS")
ALLOWED_USERS = [int(u.strip()) for u in allowed_users_env.split(",")] if allowed_users_env else []

# --- Firebase ---
fb_key_path = os.getenv("FIREBASE_KEY_PATH")
cred = credentials.Certificate(fb_key_path)
firebase_admin.initialize_app(cred)
db = firestore.client()

app = Flask(__name__)

# --- データベース保存 (トークンも保存するように変更) ---
def save_verified_user(discord_id, username, access_token):
    doc_ref = db.collection('verified_users').document(str(discord_id))
    doc_ref.set({
        'username': username,
        'access_token': access_token, # 呼び戻しに必須
        'verified_at': firestore.SERVER_TIMESTAMP,
        'status': 'success'
    })
    print(f"✅ {username} を保存（トークン保持）")

def give_role_to_user(user_id):
    try:
        guild = bot.get_guild(GUILD_ID)
        member = guild.get_member(user_id)
        if member is None:
            member = asyncio.run_coroutine_threadsafe(guild.fetch_member(user_id), bot.loop).result()
        role = guild.get_role(1481496125197516862)
        if member and role:
            asyncio.run_coroutine_threadsafe(member.add_roles(role), bot.loop).result()
            return True
        return False
    except:
        return False

# --- Web Routes ---
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/captcha-page')
def captcha_page():
    return render_template('captcha.html')

@app.route('/login')
def login():
    # スコープに guilds.join を追加したURL
    discord_login_url = f"https://discord.com/api/oauth2/authorize?client_id={CLIENT_ID}&redirect_uri={REDIRECT_URI}&response_type=code&scope=identify+guilds.join"
    return redirect(discord_login_url)

@app.route('/callback')
def callback():
    code = request.args.get('code')
    if not code: return "認証失敗"

    data = {
        'client_id': CLIENT_ID, 'client_secret': CLIENT_SECRET,
        'grant_type': 'authorization_code', 'code': code, 'redirect_uri': REDIRECT_URI
    }
    r = requests.post("https://discord.com/api/oauth2/token", data=data)
    token_data = r.json()
    access_token = token_data.get('access_token')

    if not access_token: return "トークン取得失敗"

    user_r = requests.get("https://discord.com/api/users/@me", headers={'Authorization': f'Bearer {access_token}'})
    user_data = user_r.json()
    
    save_verified_user(user_data['id'], user_data['username'], access_token)
    give_role_to_user(int(user_data['id']))

    return f"🎉 {user_data['username']}さん、認証成功！"

# --- Bot Commands ---
intents = discord.Intents.all()
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.command(name="call")
async def call(ctx, *args):
    # 権限がない場合は「存在しない」と嘘をつく
    if ctx.author.id not in ALLOWED_USERS:
        await ctx.send(f"Command \"{ctx.prefix}{ctx.invoked_with}\" is not found.")
        return

    # 全ユーザーデータを取得
    docs = list(db.collection('verified_users').stream())
    
    # --- !call verify (人数確認) ---
    if len(args) > 0 and args[0] == "verify":
        embed = discord.Embed(title="📊 認証済みユーザー統計", color=0x00ff00)
        embed.add_field(name="呼び戻し可能な総数", value=f"**{len(docs)}** 名", inline=False)
        await ctx.send(embed=embed)
        return

    # --- 呼び出しロジック ---
    target_docs = []

    if len(args) == 0:
        # !call (全員)
        target_docs = docs
    elif args[0].isdigit() and len(args[0]) < 10:
        # !call [数値] (ランダム抽出)
        count = min(int(args[0]), len(docs))
        target_docs = random.sample(docs, count)
    else:
        # !call [ID1] [ID2]... (個別指定)
        id_list = [arg for arg in args]
        target_docs = [doc for doc in docs if doc.id in id_list]

    if not target_docs:
        await ctx.send("対象ユーザーが見つかりませんでした。")
        return

    success_count = 0
    for doc in target_docs:
        data = doc.to_dict()
        user_id = doc.id
        token = data.get('access_token')
        
        url = f"https://discord.com/api/guilds/{GUILD_ID}/members/{user_id}"
        headers = {"Authorization": f"Bot {TOKEN}", "Content-Type": "application/json"}
        # access_tokenを渡して強制参加
        res = requests.put(url, json={"access_token": token}, headers=headers)
        if res.status_code in [201, 204]:
            success_count += 1

    await ctx.send(f"✅ 処理完了: {success_count} 名を呼び戻しました。")

@bot.command(name="Verify")
async def verify(ctx):
    if ctx.author.id not in ALLOWED_USERS: return
    view = discord.ui.View()
    view.add_item(discord.ui.Button(label="認証を開始する", url="http://localhost:5000"))
    await ctx.send(embed=discord.Embed(title="🛡️ Riuam Verification", description="ボタンを押してね", color=0x00ff00), view=view)

def run_web(): app.run(host="0.0.0.0", port=5000)

if __name__ == "__main__":
    t = threading.Thread(target=run_web)
    t.daemon = True
    t.start()
    bot.run(TOKEN)