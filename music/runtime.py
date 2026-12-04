"""Integração PTB, recursos isolados e renderização sob demanda."""
from __future__ import annotations

import asyncio
import base64
import io
import hashlib
import logging
import os
import secrets
import time
from pathlib import Path

import aiohttp
from aiohttp import web
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationHandlerStop, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from . import core

LOG = logging.getLogger(__name__)
_render_lock = asyncio.Lock()
_browser = None
_playwright = None
_busy = set()
_nickname = None
_is_admin = None
_ready = False
_public_text = None

HELP = """🎧 <b>Música · sua cápsula no Ecco-Mix</b>

<b>Last.fm</b>
<code>/lastfm usuario</code> conecta seu perfil público.
/capsula gera o último mês completo.
<code>/capsula 2026-11</code> escolhe outro mês.

<b>Spotify</b>
/setspotify abre seu login pessoal.
/spotify gera a cápsula das reproduções disponíveis.
<code>/spotify 2026-11</code> escolhe o mês.

<blockquote>O login pode retornar histórico parcial, sem minutos. Para minutos reais, envie seu histórico musical JSON/ZIP com a legenda <code>/spotify AAAA-MM</code>. Até 19 MB por envio.</blockquote>

<code>/setnickname nome</code> muda só o nome na cápsula; o apelido do jogo permanece.
/apagar remove apenas os dados musicais, com confirmação.

🫧 Volte a este menu com /musica."""


def enabled():
    return os.getenv("MUSIC_ENABLED", "true").lower() not in {"0", "false", "off", "no"}


async def start():
    global _ready
    if not enabled():
        return
    try:
        import asyncpg
        core.db = await asyncpg.create_pool(os.environ["DATABASE_URL"], min_size=0, max_size=2,
                                          statement_cache_size=0, command_timeout=60, timeout=20)
        await core.db.execute("""CREATE TABLE IF NOT EXISTS ecco_music_perfis(
            id BIGINT PRIMARY KEY,nick TEXT,lastfm TEXT,spotify TEXT,
            spotify_refresh TEXT,oauth_state TEXT,oauth_expira TIMESTAMPTZ)""")
        await core.db.execute("""ALTER TABLE ecco_music_perfis ADD COLUMN IF NOT EXISTS spotify_refresh TEXT,
            ADD COLUMN IF NOT EXISTS oauth_state TEXT,ADD COLUMN IF NOT EXISTS oauth_expira TIMESTAMPTZ""")
        await core.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ecco_music_oauth_state ON ecco_music_perfis(oauth_state) WHERE oauth_state IS NOT NULL")
        core.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        legacy = os.getenv("MUSIC_LEGACY_DATABASE_URL")
        await core.db.execute("CREATE TABLE IF NOT EXISTS ecco_music_migrations(source_hash TEXT PRIMARY KEY, imported_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        source_hash = hashlib.sha256(legacy.encode()).hexdigest() if legacy else None
        already_imported = await core.db.fetchval("SELECT 1 FROM ecco_music_migrations WHERE source_hash=$1", source_hash) if source_hash else False
        if legacy and legacy != os.environ["DATABASE_URL"] and not already_imported:
            connection = await asyncpg.connect(legacy, timeout=20, statement_cache_size=0)
            try:
                profiles = await connection.fetch("SELECT id,nick,lastfm,spotify,spotify_refresh FROM ecco_music_perfis")
                async with core.db.acquire() as conn, conn.transaction():
                    await conn.execute("SELECT pg_advisory_xact_lock(683642791)")
                    if await conn.fetchval("SELECT 1 FROM ecco_music_migrations WHERE source_hash=$1", source_hash):
                        profiles = []
                    await conn.executemany("""INSERT INTO ecco_music_perfis(id,nick,lastfm,spotify,spotify_refresh)
                        VALUES($1,$2,$3,$4,$5) ON CONFLICT(id) DO NOTHING""", [tuple(p) for p in profiles])
                    await conn.execute("INSERT INTO ecco_music_migrations(source_hash) VALUES($1) ON CONFLICT DO NOTHING", source_hash)
                LOG.info("Perfis musicais antigos importados sem sobrescrever perfis existentes")
            finally:
                await connection.close()
        _ready = True
    except Exception as error:
        LOG.error("Módulo musical indisponível na inicialização (%s); jogo preservado", type(error).__name__)
        await stop()


async def stop():
    global _browser, _playwright, _ready
    _ready = False
    if _browser:
        await _browser.close()
        _browser = None
    if _playwright:
        await _playwright.stop()
        _playwright = None
    if core.http:
        await core.http.close()
        core.http = None
    if core.db:
        await core.db.close()
        core.db = None


async def render(data,template=None):
    """Um Chromium reutilizado; uma imagem por vez e limite de tempo."""
    global _browser, _playwright
    async with _render_lock:
        if not _browser or not _browser.is_connected():
            from playwright.async_api import async_playwright
            if _playwright:
                await _playwright.stop()
            _playwright = await async_playwright().start()
            options = {"args": ["--disable-dev-shm-usage"], "headless": True}
            if os.getenv("MUSIC_BROWSER_EXECUTABLE"):
                options["executable_path"] = os.environ["MUSIC_BROWSER_EXECUTABLE"]
            try:
                _browser = await _playwright.chromium.launch(**options)
            except Exception:
                await _playwright.stop()
                _playwright = None
                raise
        page = await _browser.new_page()
        try:
            page.set_default_timeout(20_000)
            async def local_only(route):
                if route.request.url.startswith(("file:", "data:")):
                    await route.continue_()
                else:
                    await route.abort()
            await page.route("**/*", local_only)
            async with asyncio.timeout(50):
                await page.goto((template or (Path(__file__).parent / "Aqua.html")).resolve().as_uri())
                await page.evaluate("() => window.eccoReady.then(() => true)")
                result = await page.evaluate("data => window.renderEcco(data)", data)
            return base64.b64decode(result.split(",", 1)[1])
        finally:
            await page.close()


class DownloadAdapter:
    def __init__(self, bot):
        self.bot = bot

    async def download(self, document, destination):
        remote = await self.bot.get_file(document.file_id)
        await remote.download_to_memory(destination, read_timeout=60)
        if destination.tell() > 19_000_000:
            raise ValueError("Envie um arquivo de até 19 MB.")


class MusicMessage:
    """Adaptação mínima dos serviços originais ao python-telegram-bot."""
    def __init__(self, update, context, display_name):
        self.message = update.effective_message
        self.from_user = update.effective_user
        self.text = self.message.text or ""
        self.caption = self.message.caption or ""
        if self.caption.startswith("/"):
            parts = self.caption.split(maxsplit=1)
            self.caption = parts[0].split("@")[0].lower() + (" " + parts[1] if len(parts) == 2 else "")
        self.document = self.message.document
        self.bot = DownloadAdapter(context.bot)
        self.display_name = display_name

    async def reply(self, text, **kwargs):
        return await self.message.reply_text(text, **kwargs)


COMMANDS = {"setnickname": core.nickname, "lastfm": core.vincular, "capsula": core.capsula,
            "setspotify": core.conectar, "spotify": core.spotify}


async def dispatch(update, context):
    msg, user = update.effective_message, update.effective_user
    if not msg or not user:
        return
    command = (msg.text or msg.caption or "").split()[0].split("@")[0].lstrip("/").lower()
    if update.effective_chat.type != "private":
        await msg.reply_text("🎧 Abra o privado do Ecco-Mix e use /musica para conectar suas contas.")
        raise ApplicationHandlerStop
    if command in {"musica", "music", "help"}:
        await msg.reply_text(_public_text("musica_menu") if _public_text else HELP, parse_mode="HTML")
        raise ApplicationHandlerStop
    if not _ready:
        await msg.reply_text("🎧 A área musical está temporariamente indisponível. Tente novamente mais tarde.")
        raise ApplicationHandlerStop
    if command in {"apagar", "apagarmusica"}:
        token = secrets.token_urlsafe(10)
        context.user_data["music_delete"] = (token, time.monotonic() + 300)
        await msg.reply_text("Apagar seus vínculos Spotify/Last.fm e o nome da cápsula? Sua conta, cartas e apelido do jogo permanecem.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Apagar dados musicais", callback_data=f"music_delete|{user.id}|{token}"),
                                               InlineKeyboardButton("Cancelar", callback_data=f"music_cancel|{user.id}")]]))
        raise ApplicationHandlerStop
    if user.id in _busy:
        await msg.reply_text("🫧 Sua cápsula já está sendo preparada. Aguarde esse envio terminar.")
        raise ApplicationHandlerStop
    _busy.add(user.id)
    try:
        display_name = await asyncio.to_thread(_nickname, user.id, user.username) if _nickname else user.first_name
        if isinstance(display_name, tuple):
            display_name = display_name[0]
        m = MusicMessage(update, context, display_name)
        handler = core.documento if msg.document else COMMANDS[command]
        async with asyncio.timeout(180):
            await handler(m)
    except core.InvalidToken:
        await msg.reply_text("Reconecte o Spotify com /setspotify.")
    except ValueError as error:
        await msg.reply_text(str(error))
    except (aiohttp.ClientError, TimeoutError):
        await msg.reply_text("A consulta musical demorou para responder. Tente novamente em instantes.")
    except Exception as error:
        LOG.error("Falha musical em /%s (%s)", command, type(error).__name__)
        await msg.reply_text("Não consegui preparar sua cápsula agora. Tente novamente; se continuar, avise a equipe.")
    finally:
        _busy.discard(user.id)
    raise ApplicationHandlerStop


async def delete_callback(update, context):
    q = update.callback_query
    parts = q.data.split("|")
    if str(q.from_user.id) != parts[1]:
        await q.answer("Esse menu pertence a outra pessoa.")
        raise ApplicationHandlerStop
    await q.answer()
    if parts[0] == "music_cancel":
        context.user_data.pop("music_delete", None)
        await q.edit_message_text("Exclusão cancelada. Seus dados musicais foram mantidos.")
    else:
        saved = context.user_data.get("music_delete")
        if not saved or len(parts) != 3 or not secrets.compare_digest(saved[0], parts[2]) or saved[1] < time.monotonic():
            await q.edit_message_text("Confirmação expirada. Use /apagar novamente.")
        elif q.from_user.id in _busy:
            await q.edit_message_text("Aguarde sua cápsula terminar e use /apagar novamente.")
        elif _ready:
            await core.db.execute("DELETE FROM ecco_music_perfis WHERE id=$1", q.from_user.id)
            context.user_data.pop("music_delete", None)
            await q.edit_message_text("Dados musicais apagados. Sua conta, cartas e apelido do Ecco-Mix continuam intactos.")
        else:
            await q.edit_message_text("Área musical indisponível. Nenhum dado foi apagado; tente novamente mais tarde.")
    raise ApplicationHandlerStop


async def oauth_callback(request):
    if not _ready:
        return web.Response(status=503, text="Área musical indisponível. Tente conectar novamente mais tarde.")
    try:
        return await core.callback(request)
    except Exception as error:
        LOG.error("Falha no retorno Spotify (%s)", type(error).__name__)
        return web.Response(status=400, text="Não foi possível conectar. Volte ao bot e use /setspotify novamente.")


async def status(update, context):
    if not update.effective_user or not _is_admin(update.effective_user.id):
        return
    text = ("🎧 Música · diagnóstico\n\n"
            f"Módulo: {'pronto' if _ready else 'indisponível/desligado'}\n"
            f"Last.fm: {'chave configurada' if os.getenv('LASTFM_API_KEY') else 'falta LASTFM_API_KEY'}\n"
            f"Spotify: {'credenciais configuradas' if all(os.getenv(k) for k in ('SPOTIFY_CLIENT_ID','SPOTIFY_CLIENT_SECRET')) else 'faltam credenciais'}\n"
            f"Imagem: {'renderizador em uso' if _browser and _browser.is_connected() else 'inicia na primeira geração'}\n\n"
            "Guia de ativação: ATIVAR-MUSICA.md no repositório. Teste /musica no privado.")
    await update.effective_message.reply_text(text)
    raise ApplicationHandlerStop


def register(app, nickname, is_admin, public_text=None):
    global _nickname, _is_admin, _public_text
    _nickname, _is_admin, _public_text = nickname, is_admin, public_text
    app.add_handler(CommandHandler(["musica", "music", "help", "apagar", "apagarmusica", *COMMANDS], dispatch))
    app.add_handler(CallbackQueryHandler(delete_callback, pattern=r"^music_(?:delete|cancel)\|"))
    app.add_handler(MessageHandler(filters.Document.ALL & filters.CaptionRegex(r"(?i)^/spotify(?:@\w+)?(?:\s|$)"), dispatch))
