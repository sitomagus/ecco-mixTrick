"""Serviços Last.fm/Spotify adaptados do Ecco-Music original."""
import asyncio,base64,hashlib,io,os,secrets,time,zipfile
from pathlib import Path
from urllib.parse import urlencode
from cryptography.fernet import Fernet,InvalidToken
import aiohttp
from aiohttp import web
from telegram import Message,InlineKeyboardButton,InlineKeyboardMarkup
from .data import Ranking,importar,periodo

ROOT=Path(__file__).resolve().parent
db=None
http=None
last_call=0.0
api_lock=asyncio.Lock()

async def enviar(m,dados,legenda):
    from .runtime import render
    imagem=await render(dados)
    await m.message.reply_photo(io.BytesIO(imagem),caption=legenda,filename="Ecco-Mix-musica.png",read_timeout=60,write_timeout=60)

async def salvar(uid, campo, valor):
    if campo not in {"nick", "lastfm", "spotify"}:
        raise ValueError("Campo de perfil inválido")
    await db.execute(f"""INSERT INTO ecco_music_perfis(id,{campo}) VALUES ($1,$2)
        ON CONFLICT(id) DO UPDATE SET {campo}=EXCLUDED.{campo}""", uid, valor)

async def perfil(m):
    return await db.fetchrow("SELECT * FROM ecco_music_perfis WHERE id=$1", m.from_user.id)

def argumento(m):
    partes = m.text.split(maxsplit=1)
    return partes[1].strip() if len(partes)>1 else ""

async def nickname(m: Message):
    nome = argumento(m)
    if not nome or len(nome)>40 or not nome.isprintable():
        return await m.reply("Use /setnickname seguido de um nome de até 40 caracteres. Ele muda apenas a cápsula musical, não seu apelido do jogo.")
    await salvar(m.from_user.id, "nick", nome)
    await m.reply(f"Apelido salvo: {nome}")

async def vincular(m: Message):
    nome = argumento(m)
    if not nome or len(nome)>64 or any(c.isspace() for c in nome):
        return await m.reply("Use /lastfm com o nome do seu perfil público.")
    await salvar(m.from_user.id, "lastfm", nome)
    await m.reply(f"Perfil escolhido: {nome}. Use /capsula para gerar sua cápsula.")

async def pagina(nome, inicio, fim, numero):
    global last_call
    params = dict(method="user.getRecentTracks", user=nome, api_key=os.environ["LASTFM_API_KEY"],
                  format="json", limit=200, page=numero)
    params.update({"from":inicio-1, "to":fim})
    for tentativa in range(3):
        async with api_lock:
            await asyncio.sleep(max(0, last_call + .35 - time.monotonic()))
            last_call = time.monotonic()
            async with http.get("https://ws.audioscrobbler.com/2.0/", params=params) as resp:
                status = resp.status
                body = await resp.json(content_type=None) if status < 500 and status != 429 else {}
        if status in (429, 500, 502, 503, 504) or body.get("error") in (11, 16, 29):
            await asyncio.sleep(2**tentativa)
            continue
        if status != 200 or "recenttracks" not in body:
            raise ValueError("O Last.fm não liberou o histórico. Confira o usuário, a privacidade do perfil e a chave da API.")
        return body["recenttracks"]
    raise ValueError("O Last.fm está ocupado. Tente novamente em instantes.")

async def capsula(m: Message):
    p = await perfil(m)
    if not p or not p["lastfm"]:
        return await m.reply("Primeiro escolha seu perfil com /lastfm usuario.")
    if not os.getenv("LASTFM_API_KEY"):
        return await m.reply("O Last.fm ainda não foi ativado pela equipe. Você pode usar o histórico Spotify em arquivo enquanto isso; veja /musica.")
    try:
        inicio, fim = periodo(argumento(m))
        de = int(inicio.timestamp())
        ate = min(int(fim.timestamp()), int(time.time()))
        ranking = Ranking()
        numero = 1
        while True:
            if numero > 1000:
                raise ValueError("Histórico muito extenso. Escolha outro período ou tente mais tarde.")
            lote = await pagina(p["lastfm"], de, ate, numero)
            for row in lote.get("track", []):
                stamp = row.get("date", {}).get("uts")
                if stamp and de <= int(stamp) < ate:
                    ranking.somar(row["artist"]["#text"], row["name"])
            if numero >= int(lote.get("@attr", {}).get("totalPages", 0)):
                break
            numero += 1
        dados = ranking.card(inicio, (p["nick"] if p else None) or m.display_name, False)
        await enviar(m, dados, f"Last.fm · {p['lastfm']} · {inicio:%m/%Y} · reproduções registradas")
    except ValueError as e:
        await m.reply(str(e))
    except (aiohttp.ClientError, TimeoutError):
        await m.reply("O Last.fm não respondeu. Tente novamente.")

def redirect_uri():
    base = os.getenv("WEBHOOK_URL") or os.environ["RENDER_EXTERNAL_URL"]
    return base.rstrip("/") + "/spotify/callback"

def token_cipher():
    key = hashlib.sha256(("ecco/spotify/" + os.environ["SPOTIFY_CLIENT_SECRET"]).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))

async def tokens(form):
    auth = aiohttp.BasicAuth(os.environ["SPOTIFY_CLIENT_ID"], os.environ["SPOTIFY_CLIENT_SECRET"])
    async with http.post("https://accounts.spotify.com/api/token", auth=auth, data=form) as resp:
        if resp.status == 400:
            raise ValueError("A autorização expirou. Use /setspotify para conectar novamente.")
        if resp.status != 200:
            raise ValueError("Falha ao acessar o Spotify. Confira as credenciais do aplicativo ou tente mais tarde.")
        return await resp.json()

async def iniciar_login(m):
    if not all(os.getenv(k) for k in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET")):
        return await m.reply("O login do Spotify ainda não foi ativado pela equipe. Você pode enviar seu histórico em JSON/ZIP; veja /musica.")
    state = secrets.token_urlsafe(32)
    digest = hashlib.sha256(state.encode()).hexdigest()
    await db.execute("""INSERT INTO ecco_music_perfis(id,oauth_state,oauth_expira)
        VALUES ($1,$2,now()+interval '10 minutes') ON CONFLICT(id) DO UPDATE
        SET oauth_state=EXCLUDED.oauth_state, oauth_expira=EXCLUDED.oauth_expira""",
        m.from_user.id, digest)
    url = "https://accounts.spotify.com/authorize?" + urlencode(dict(
        client_id=os.environ["SPOTIFY_CLIENT_ID"], response_type="code",
        redirect_uri=redirect_uri(), scope="user-read-recently-played", state=state, show_dialog="true"))
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(text="Entrar com Spotify", url=url)]])
    await m.reply("Abra seu link pessoal em até 10 minutos e autorize a leitura das suas reproduções recentes.", reply_markup=kb)

async def callback(request):
    state = request.query.get("state", "")
    digest = hashlib.sha256(state.encode()).hexdigest()
    async with db.acquire() as conn, conn.transaction():
        uid = await conn.fetchval("""UPDATE ecco_music_perfis SET oauth_state=NULL,oauth_expira=NULL
            WHERE oauth_state=$1 AND oauth_expira>now() RETURNING id""", digest)
        if uid is None:
            return web.Response(status=400, text="Link usado ou expirado. Volte ao Telegram e envie /setspotify.")
        code = request.query.get("code")
        if not code or request.query.get("error"):
            return web.Response(text="Login cancelado. Pode voltar ao Telegram.")
        try:
            result = await tokens(dict(grant_type="authorization_code", code=code, redirect_uri=redirect_uri()))
        except (aiohttp.ClientError, TimeoutError, ValueError):
            return web.Response(status=400, text="Não foi possível concluir. Confira a configuração e use /setspotify de novo.")
        secret = token_cipher().encrypt(result["refresh_token"].encode()).decode()
        await conn.execute("UPDATE ecco_music_perfis SET spotify_refresh=$2 WHERE id=$1", uid, secret)
    return web.Response(text="Spotify conectado! Volte ao Telegram e envie /spotify para receber a foto.")

async def acesso(uid):
    async with db.acquire() as conn, conn.transaction():
        saved = await conn.fetchval("SELECT spotify_refresh FROM ecco_music_perfis WHERE id=$1 FOR UPDATE", uid)
        if not saved:
            return None
        refresh = token_cipher().decrypt(saved.encode()).decode()
        result = await tokens(dict(grant_type="refresh_token", refresh_token=refresh))
        if result.get("refresh_token"):
            rotated = token_cipher().encrypt(result["refresh_token"].encode()).decode()
            await conn.execute("UPDATE ecco_music_perfis SET spotify_refresh=$2 WHERE id=$1", uid, rotated)
        return result["access_token"]

async def mensal_spotify(access, inicio, fim, apelido):
    from datetime import datetime
    de = int(inicio.timestamp() * 1000)
    cursor = min(int(time.time() * 1000) + 1, int(fim.timestamp() * 1000))
    ranking = Ranking()
    alcancou_inicio = False
    pages = 0
    seen = set()
    while cursor > de:
        pages += 1
        if pages > 1000:
            raise ValueError("Histórico extenso demais para esta consulta.")
        async with http.get("https://api.spotify.com/v1/me/player/recently-played",
                            headers={"Authorization": "Bearer " + access},
                            params={"before": cursor, "limit": 50}) as resp:
            if resp.status in (401, 403):
                raise ValueError("Use /setspotify e autorize a leitura das reproduções recentes. Confira o acesso do usuário no Spotify Dashboard.")
            if resp.status == 429:
                raise ValueError("O Spotify limitou as consultas. Tente novamente mais tarde.")
            if resp.status != 200:
                raise ValueError("Falha ao consultar o histórico do Spotify. Tente novamente.")
            items = (await resp.json()).get("items", [])
        if not items:
            break
        anterior = cursor
        for row in items:
            stamp = round(datetime.fromisoformat(row["played_at"].replace("Z","+00:00")).timestamp()*1000)
            anterior = min(anterior, stamp)
            if stamp < de:
                alcancou_inicio = True
            track = row.get("track") or {}
            artists = track.get("artists") or []
            key = (stamp, track.get("id") or track.get("name"))
            if key not in seen and de <= stamp < cursor and artists and track.get("name"):
                seen.add(key)
                ranking.somar(artists[0]["name"], track["name"])
        if anterior >= cursor:
            break
        cursor = anterior
        if cursor <= de:
            alcancou_inicio = True
    if not ranking.faixas:
        raise ValueError(f"O Spotify não retornou reproduções de {inicio:%m/%Y} pelo login. Para gerar a cápsula desse mês, envie o histórico exportado com a legenda /spotify {inicio:%Y-%m}.")
    dados = ranking.card(inicio, apelido, False)
    dados["spotifyMensal"] = True
    periodo_label = f"{inicio:%m/%Y}"
    cobertura = "reproduções disponíveis" if alcancou_inicio else "histórico parcial"
    if fim.timestamp() > time.time():
        cobertura += " · mês em andamento"
    dados["periodoTexto"] = f"Spotify · {periodo_label} · {cobertura}"
    return dados, f"Spotify · {periodo_label} · {cobertura}. Contagem de reproduções retornadas pelo Spotify."

async def conectar(m: Message):
    await iniciar_login(m)

async def spotify(m: Message):
    try:
        inicio, fim = periodo(argumento(m))
    except ValueError as erro:
        return await m.reply(str(erro))
    if not os.getenv("SPOTIFY_CLIENT_SECRET") or not os.getenv("SPOTIFY_CLIENT_ID"):
        return await iniciar_login(m)
    try:
        access = await acesso(m.from_user.id)
        if not access:
            return await iniciar_login(m)
        p = await perfil(m)
        dados, legenda = await mensal_spotify(access, inicio, fim, (p['nick'] if p else None) or m.display_name)
        await enviar(m, dados, legenda)
    except InvalidToken:
        await m.reply("Reconecte sua conta usando /setspotify.")
    except ValueError as erro:
        await m.reply(str(erro))
    except (aiohttp.ClientError, TimeoutError):
        await m.reply("O Spotify demorou para responder. Tente de novo.")

async def documento(m: Message):
    p = await perfil(m)
    partes = (m.caption or "").strip().split(maxsplit=1)
    if not partes or partes[0] != "/spotify":
        return await m.reply("Envie o histórico com a legenda /spotify AAAA-MM.")
    try:
        inicio, fim = periodo(partes[1] if len(partes) == 2 else "")
    except ValueError as e:
        return await m.reply(str(e))
    doc = m.document
    if (doc.file_size or 0)>19_000_000 or not (doc.file_name or "").lower().endswith((".zip",".json")):
        return await m.reply("Envie um JSON ou ZIP do histórico musical com até 19 MB.")
    arquivo = io.BytesIO()
    await m.bot.download(doc, destination=arquivo)

    try:
        rank = await asyncio.to_thread(importar, arquivo.getvalue(), inicio, fim)
        dados = rank.card(inicio, (p["nick"] if p else None) or m.display_name, True)
    except (ValueError, KeyError, TypeError, AttributeError, RuntimeError, OSError, zipfile.BadZipFile):
        return await m.reply("Não encontrei histórico musical válido nesse período. Confira o mês e os JSONs de streaming enviados.")
    conta = f" · {p['spotify']}" if p and p["spotify"] else ""
    await enviar(m, dados, f"Spotify{conta} · {inicio:%m/%Y} · tempo ouvido no histórico enviado")

async def apagar(m: Message):
    await db.execute("DELETE FROM ecco_music_perfis WHERE id=$1", m.from_user.id)
    await m.reply("Seus vínculos e preferências musicais foram apagados. Sua conta, cartas e apelido do Ecco-Mix continuam intactos.")
