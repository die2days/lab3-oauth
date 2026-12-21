import os
import secrets
from urllib.parse import urlencode

import requests
from flask import Flask, redirect, render_template_string, request, session

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

BASE_URL = os.environ.get("BASE_URL", "https://localhost:8443").rstrip("/")

PROVIDERS = {
    "google": {
        "name": "Google",
        "client_id": os.environ.get("GOOGLE_CLIENT_ID"),
        "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET"),
        "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "userinfo_url": "https://openidconnect.googleapis.com/v1/userinfo",
        "scope": "openid email profile",
    },
    "github": {
        "name": "GitHub",
        "client_id": os.environ.get("GITHUB_CLIENT_ID"),
        "client_secret": os.environ.get("GITHUB_CLIENT_SECRET"),
        "authorize_url": "https://github.com/login/oauth/authorize",
        "token_url": "https://github.com/login/oauth/access_token",
        "userinfo_url": "https://api.github.com/user",
        "scope": "read:user user:email",
    },
    "discord": {
        "name": "Discord",
        "client_id": os.environ.get("DISCORD_CLIENT_ID"),
        "client_secret": os.environ.get("DISCORD_CLIENT_SECRET"),
        "authorize_url": "https://discord.com/oauth2/authorize",
        "token_url": "https://discord.com/api/oauth2/token",
        "userinfo_url": "https://discord.com/api/users/@me",
        "scope": "identify email",
    },
}

PAGE = """<!doctype html>
<html lang="uk"><head><meta charset="utf-8"><title>{{ title }}</title>
<style>
body{font-family:Arial,sans-serif;max-width:420px;margin:60px auto;text-align:center}
.btn{display:block;margin:12px 0;padding:14px;border:1px solid #888;border-radius:6px;
text-decoration:none;color:#000;background:#f4f4f4;font-size:16px;cursor:pointer;width:100%}
.off{color:#999;background:#eee;cursor:not-allowed}
img{border-radius:50%;width:96px;height:96px}
</style></head><body>{{ body|safe }}</body></html>"""


def page(title, body):
    return render_template_string(PAGE, title=title, body=body)


def redirect_uri(provider):
    return f"{BASE_URL}/callback/{provider}"


@app.route("/")
def index():
    return redirect("/profile" if "user" in session else "/login")


@app.route("/login")
def login():
    buttons = ""
    for key, p in PROVIDERS.items():
        if p["client_id"] and p["client_secret"]:
            buttons += f'<a class="btn" href="/auth/{key}">Увійти через {p["name"]}</a>'
        else:
            buttons += f'<span class="btn off">Увійти через {p["name"]} (не налаштовано)</span>'
    return page("Вхід", "<h1>Вхід</h1>" + buttons)


@app.route("/auth/<provider>")
def auth(provider):
    p = PROVIDERS.get(provider)
    if not p or not p["client_id"]:
        return redirect("/login")
    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state
    params = {
        "client_id": p["client_id"],
        "redirect_uri": redirect_uri(provider),
        "response_type": "code",
        "scope": p["scope"],
        "state": state,
    }
    return redirect(p["authorize_url"] + "?" + urlencode(params))


@app.route("/callback/<provider>")
def callback(provider):
    p = PROVIDERS.get(provider)
    if not p:
        return redirect("/login")
    if request.args.get("error"):
        return page("Помилка", f"<h1>Помилка</h1><p>{request.args['error']}</p><a href='/login'>Назад</a>"), 400
    expected = session.pop("oauth_state", None)
    if not expected or request.args.get("state") != expected:
        return page("Помилка", "<h1>Невірний state</h1><a href='/login'>Назад</a>"), 400
    code = request.args.get("code")
    if not code:
        return redirect("/login")

    token_resp = requests.post(
        p["token_url"],
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri(provider),
            "client_id": p["client_id"],
            "client_secret": p["client_secret"],
        },
        headers={"Accept": "application/json"},
        timeout=15,
    ).json()
    access_token = token_resp.get("access_token")
    if not access_token:
        return page("Помилка", "<h1>Токен не отримано</h1><a href='/login'>Назад</a>"), 400

    headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json", "User-Agent": "lab3-oauth/1.0"}
    data = requests.get(p["userinfo_url"], headers=headers, timeout=15).json()

    if provider == "github":
        name = data.get("name") or data.get("login")
        picture = data.get("avatar_url")
        email = data.get("email")
        if not email:
            emails = requests.get("https://api.github.com/user/emails", headers=headers, timeout=15).json()
            if isinstance(emails, list):
                primary = [e for e in emails if e.get("primary")]
                email = (primary or emails or [{}])[0].get("email")
    elif provider == "discord":
        name = data.get("global_name") or data.get("username")
        email = data.get("email")
        picture = None
        if data.get("avatar"):
            picture = f"https://cdn.discordapp.com/avatars/{data['id']}/{data['avatar']}.png"
    else:
        name = data.get("name")
        email = data.get("email")
        picture = data.get("picture")

    session["user"] = {"name": name, "email": email, "picture": picture, "provider": p["name"]}
    session["access_token"] = access_token
    return redirect("/profile")


@app.route("/profile")
def profile():
    user = session.get("user")
    if not user:
        return redirect("/login")
    token = session.get("access_token", "")
    avatar = f'<img src="{user["picture"]}" alt="avatar">' if user.get("picture") else ""
    body = (
        f"<h1>Профіль</h1>{avatar}"
        f"<p>Ім’я: {user['name']}</p><p>Email: {user['email'] or 'не надано'}</p>"
        f"<p>Провайдер: {user['provider']}</p>"
        f"<p>Токен у сесії: {token[:6]}…</p>"
        '<form method="post" action="/logout"><button class="btn">Вийти</button></form>'
    )
    return page("Профіль", body)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect("/login")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8443, ssl_context=("cert.pem", "key.pem"))
