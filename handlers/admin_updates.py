"""Avisos de atualização da equipe, publicados no privado após o deploy."""
import json
import logging
import os
from pathlib import Path
from datetime import date as _date

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import Forbidden, RetryAfter

__all__ = ["notificar_atualizacao_admins", "cmd_atualizacoes", "callback_atualizacoes"]


def bind_namespace(namespace):
    globals().update({k: v for k, v in namespace.items() if not k.startswith("__")})


def _releases():
    data = json.loads((Path(__file__).resolve().parent.parent / "updates.json").read_text(encoding="utf-8"))
    releases = data["releases"]
    seen = set()
    for release in releases:
        rid = release["id"]
        if not rid or len(rid.encode()) > 38 or "|" in rid or rid in seen:
            raise ValueError("ID de atualização inválido ou duplicado")
        seen.add(rid)
        _release_date(release)
        if any(old not in seen or old == rid for old in release.get('supersedes', [])):
            raise ValueError('A revisão só pode substituir atualizações anteriores')
        if not release["pages"] or any(not isinstance(p, str) or not p.strip() or len(p) > 3000 for p in release["pages"]):
            raise ValueError("Atualização precisa de páginas curtas não vazias")
    return releases


def _release_date(release):
    """Usa a data editorial, nunca o fuso ou a data do servidor no momento da leitura."""
    return _date.fromisoformat(release.get('date') or release['id'][:10])


def _history(releases):
    superseded={old for release in releases for old in release.get('supersedes', [])}
    return [(release,body) for release in reversed(releases)
            if release['id'] not in superseded for body in release['pages']]


def _page(release, page):
    releases = _releases()
    index = next(i for i,r in enumerate(releases) if r['id']==release['id'])
    history = [(release,body) for body in release['pages']] if release.get('standalone') else _history(releases[:index+1])
    total = len(history)
    page = max(0, min(page, total - 1))
    owner,body=history[page]
    date_label=_release_date(owner).strftime('%d/%m/%Y')
    heading=f'🫧 <b>Atualização do dia · {date_label}</b>'
    prefix = f"adminnews|{release['id']}"
    buttons = []
    if page:
        buttons.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"{prefix}|{page-1}"))
    buttons.append(InlineKeyboardButton(f"{page+1}/{total}", callback_data="adminnews|noop"))
    if page + 1 < total:
        buttons.append(InlineKeyboardButton("Próxima ➡️", callback_data=f"{prefix}|{page+1}"))
    return heading+'\n📖 Guia da equipe: /admininfo\n\n'+body+f"\n\n🧭 {page+1}/{total}", InlineKeyboardMarkup([buttons]+([[InlineKeyboardButton('📣 Revisar aviso público',callback_data='newsreview|'+release['id'])]] if release.get('public_summary') else []))


def _can_read(user_id):
    if user_id in SUPER_ADMINS:
        return True
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM admins WHERE user_id=%s", (user_id,))
        return cur.fetchone() is not None
    finally:
        cur.close(); conn.close()


async def cmd_atualizacoes(update, context):
    if not _can_read(update.effective_user.id):
        await update.effective_message.reply_text("Este aviso é exclusivo para a equipe.")
        return
    if update.effective_chat.type != "private":
        await update.effective_message.reply_text("Abra /atualizacoes no meu privado para consultar os avisos da equipe.")
        return
    releases = _releases()
    if not releases:
        await update.effective_message.reply_text("Ainda não há atualizações registradas.")
        return
    text, markup = _page(releases[-1], 0)
    sent = await update.effective_message.reply_text(text, parse_mode="HTML", reply_markup=markup)
    await _store_and_remove(context.bot, update.effective_user.id, releases[-1], sent.message_id)


async def _store_and_remove(bot, user_id, release, message_id):
    conn=get_db();cur=conn.cursor()
    try:
        cur.execute("""CREATE TABLE IF NOT EXISTS admin_update_deliveries (
            release_id TEXT NOT NULL, user_id BIGINT NOT NULL, commit_id TEXT NOT NULL,
            status TEXT NOT NULL, atualizado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY(release_id,user_id))""")
        cur.execute('ALTER TABLE admin_update_deliveries ADD COLUMN IF NOT EXISTS message_id BIGINT')
        cur.execute('SELECT message_id FROM admin_update_deliveries WHERE user_id=%s AND message_id IS NOT NULL AND message_id<>%s',(user_id,message_id))
        previous=sorted({r[0] for r in cur.fetchall()})
        # Inclui consultas manuais em /atualizacoes no controle de substituição.
        cur.execute("""INSERT INTO admin_update_deliveries(release_id,user_id,commit_id,status,message_id)
            VALUES(%s,%s,%s,'sent',%s) ON CONFLICT(release_id,user_id)
            DO UPDATE SET message_id=EXCLUDED.message_id,status='sent',atualizado_em=NOW()""",
            (release['id'],user_id,os.environ.get('RENDER_GIT_COMMIT','manual'),message_id))
        conn.commit()
        # Exceção editorial por atualização: entrega separada sem apagar a anterior.
        if release.get('preserve_previous', False):
            return
        for old_id in previous:
            try:
                await bot.delete_message(chat_id=user_id,message_id=old_id)
                cur.execute('UPDATE admin_update_deliveries SET message_id=NULL WHERE user_id=%s AND message_id=%s',(user_id,old_id))
                conn.commit()
            except Exception:
                logging.warning('Telegram não permitiu remover um aviso anterior; novo aviso entregue.')
    finally:
        cur.close();conn.close()


async def callback_atualizacoes(update, context):
    q = update.callback_query
    if not _can_read(q.from_user.id) or update.effective_chat.type != "private":
        await q.answer("Aviso exclusivo da equipe, no privado do bot.", show_alert=True)
        return
    parts = q.data.split("|")
    if parts[1] == "noop":
        await q.answer(); return
    release = next((r for r in _releases() if r["id"] == parts[1]), None)
    if not release:
        await q.answer("Aviso indisponível. Abra /atualizacoes.", show_alert=True); return
    text, markup = _page(release, int(parts[2]))
    await q.answer()
    await q.edit_message_text(text, parse_mode="HTML", reply_markup=markup)


async def notificar_atualizacao_admins(bot):
    """Evita reenvios em reinícios e deploys simultâneos. Falhas não derrubam o bot."""
    conn = None
    cur = None
    locked = False
    try:
        releases = _releases()
        if not releases or not releases[-1].get("notify", False):
            return
        # Render define este identificador após compilar o commit publicado.
        # Desenvolvimento local nunca dispara avisos automáticos.
        commit = os.environ.get("RENDER_GIT_COMMIT", "").strip()
        if not commit:
            return
        release = releases[-1]
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT pg_try_advisory_lock(hashtext('ecco_admin_updates'))")
        locked = bool(cur.fetchone()[0])
        if not locked:
            return
        cur.execute("""CREATE TABLE IF NOT EXISTS admin_update_deliveries (
            release_id TEXT NOT NULL, user_id BIGINT NOT NULL,
            commit_id TEXT NOT NULL, status TEXT NOT NULL,
            atualizado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY(release_id,user_id)
        )""")
        cur.execute('ALTER TABLE admin_update_deliveries ADD COLUMN IF NOT EXISTS message_id BIGINT')
        cur.execute("SELECT user_id FROM admins ORDER BY user_id")
        recipients = sorted(set(SUPER_ADMINS) | {r[0] for r in cur.fetchall()})
        conn.commit()
        text, markup = _page(release, 0)
        for user_id in recipients:
            cur.execute("SELECT status FROM admin_update_deliveries WHERE release_id=%s AND user_id=%s", (release["id"], user_id))
            row = cur.fetchone()
            if row and row[0] in ("sent", "sending", "blocked"):
                continue
            # Registrar antes do envio evita duplicar se o processo cair após a entrega.
            cur.execute("""INSERT INTO admin_update_deliveries(release_id,user_id,commit_id,status)
                VALUES(%s,%s,%s,'sending') ON CONFLICT(release_id,user_id)
                DO UPDATE SET status='sending',atualizado_em=NOW()""", (release["id"], user_id, commit))
            conn.commit()
            try:
                sent = await bot.send_message(chat_id=user_id, text=text, parse_mode="HTML", reply_markup=markup)
                await _store_and_remove(bot,user_id,release,sent.message_id)
                status = "sent"
            except Forbidden:
                status = "blocked"
                logging.warning("Aviso de atualização não entregue: integrante precisa iniciar ou desbloquear o bot.")
            except RetryAfter as exc:
                status = "pending"
                logging.warning("Telegram limitou o envio de avisos; será retomado no próximo início.")
                cur.execute("UPDATE admin_update_deliveries SET status=%s WHERE release_id=%s AND user_id=%s", (status, release["id"], user_id))
                conn.commit()
                break
            except Exception:
                # Entrega pode ter ocorrido antes de uma falha de conexão: não repetir.
                status = "sending"
                logging.exception("Não foi possível confirmar a entrega de um aviso de atualização.")
            cur.execute("UPDATE admin_update_deliveries SET status=%s,atualizado_em=NOW() WHERE release_id=%s AND user_id=%s", (status, release["id"], user_id))
            conn.commit()
    except Exception:
        logging.exception("Falha nos avisos da equipe; funcionamento do bot preservado.")
        if conn:
            conn.rollback()
    finally:
        if cur and locked:
            try:
                cur.execute("SELECT pg_advisory_unlock(hashtext('ecco_admin_updates'))")
                conn.commit()
            except Exception:
                logging.exception("Falha ao liberar trava de avisos.")
        if cur:
            cur.close()
        if conn:
            conn.close()
