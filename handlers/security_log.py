"""Observação de callbacks; não constitui prova de fraude nem bloqueio financeiro."""
import asyncio,hashlib,io,json,logging,os
from datetime import datetime,timezone
from html import escape
from zoneinfo import ZoneInfo
from telegram.error import ChatMigrated
from .beta_common import tx,S

SCHEMA="""
CREATE TABLE IF NOT EXISTS security_clicks(
 callback_id TEXT PRIMARY KEY,at TIMESTAMPTZ NOT NULL DEFAULT now(),user_id BIGINT NOT NULL,
 username TEXT NOT NULL,flow TEXT NOT NULL,action TEXT NOT NULL,operation TEXT NOT NULL,
 button TEXT NOT NULL,chat_id BIGINT,message_id BIGINT);
CREATE INDEX IF NOT EXISTS security_clicks_window ON security_clicks(user_id,at);
CREATE TABLE IF NOT EXISTS security_alerts(
 id BIGSERIAL PRIMARY KEY,at TIMESTAMPTZ NOT NULL DEFAULT now(),user_id BIGINT NOT NULL,
 details JSONB NOT NULL,sent BOOLEAN NOT NULL DEFAULT FALSE);
CREATE TABLE IF NOT EXISTS security_alert_clock(user_id BIGINT PRIMARY KEY,last_alert TIMESTAMPTZ NOT NULL);
"""

def identity(q):
    data=q.data or '';parts=data.split('|');flow=parts[0][:32]
    action=parts[1][:32] if len(parts)>1 else 'abrir'
    if not action.replace('_','').isalpha():action='selecionar'
    # Tokens de confirmação nunca são publicados ou guardados em texto aberto.
    operation=hashlib.sha256(f'{q.message.chat.id}:{q.message.message_id}:{data}'.encode()).hexdigest()[:16]
    button='Botão sem rótulo'
    markup=getattr(q.message,'reply_markup',None)
    if markup:
        for row in markup.inline_keyboard:
            for b in row:
                if b.callback_data==data:button=b.text[:100]
    return flow,action,operation,button

def record(q,fields):
    flow,action,operation,button=fields;uid=q.from_user.id
    with tx() as cur:
        cur.execute('SELECT pg_advisory_xact_lock(%s)',(uid,))
        cur.execute("""INSERT INTO security_clicks(callback_id,user_id,username,flow,action,operation,button,chat_id,message_id)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING callback_id""",
        (q.id,uid,q.from_user.username or '',flow,action,operation,button,q.message.chat.id,q.message.message_id))
        if not cur.fetchone():return None
        cur.execute("""SELECT COUNT(*),COUNT(*) FILTER(WHERE operation=%s AND at>=now()-interval '3 seconds')
          FROM security_clicks WHERE user_id=%s AND at>=now()-interval '10 seconds'""",(operation,uid))
        total,repeated=cur.fetchone()
        # Um aviso ao cruzar cada faixa; todos os cliques continuam registrados.
        if not ((repeated >= 5 and repeated % 5 == 0) or (total >= 15 and total % 15 == 0)):return None
        details=dict(user=uid,username=q.from_user.username or '',flow=flow,action=action,operation=operation,
            button=button,chat=q.message.chat.id,message=q.message.message_id,clicks_10s=total,same_button_3s=repeated,
            observed_at=datetime.now(timezone.utc).isoformat(),status='Atividade incomum; resultado da transferência não inferido.')
        cur.execute('INSERT INTO security_alerts(user_id,details) VALUES(%s,%s::jsonb) RETURNING id',(uid,json.dumps(details,ensure_ascii=False)))
        return cur.fetchone()[0],details

def alert_text(d):
    when=datetime.fromisoformat(d['observed_at']).astimezone(ZoneInfo('America/Sao_Paulo')).strftime('%d/%m/%Y %H:%M:%S %Z')
    reason=escape(d.get('reason','Frequência elevada'))
    kind='Ação bloqueada' if d.get('reason') else 'Frequência elevada'
    return (f'🛡️ <b>Ecco-Mix · {kind}</b>\n'
        '╭────────────────────\n'
        f"│ 👤 <b>Jogador</b>  @{escape(d['username']) or 'sem_username'}\n"
        f"│ 🆔 <code>{d['user']}</code>\n"
        f"│ 🧭 <b>Fluxo</b>  <code>{escape(d['flow'])} · {escape(d['action'])}</code>\n"
        f"│ 🔘 <b>Botão</b>  {escape(d['button'])}\n"
        f"│ 🕒 <b>Quando</b>  {when}\n"
        '╰────────────────────\n\n'
        f'<blockquote>📡 <b>O que aconteceu</b>\n{reason}\n\n'
        f"⚡ {d['same_button_3s']} no mesmo botão · 3 s\n"
        f"📊 {d['clicks_10s']} do jogador · 10 s</blockquote>\n\n"
        f"<i>📍 Chat <code>{d['chat']}</code> · msg <code>{d['message']}</code> · ref. <code>{d['operation']}</code></i>\n"
        '<i>🪼 Sinal para revisão da equipe. Nenhum banimento automático.</i>')


def diagnostics():
    with tx() as cur:
        cur.execute("""SELECT user_id,MAX(username),flow,button,COUNT(*),
          COUNT(*) FILTER(WHERE at>=now()-interval '10 seconds'),
          COUNT(*) FILTER(WHERE at>=now()-interval '3 seconds'),MAX(at)
          FROM security_clicks WHERE at>=now()-interval '15 minutes'
          GROUP BY user_id,flow,button ORDER BY MAX(at) DESC LIMIT 10""")
        clicks=cur.fetchall()
        cur.execute("""SELECT user_id,COUNT(*) FILTER(WHERE at>=now()-interval '24 hours'),COUNT(*)
          FROM security_alerts WHERE at>=now()-interval '7 days'
          GROUP BY user_id ORDER BY COUNT(*) DESC LIMIT 10""")
        ranking=cur.fetchall()
    return clicks,ranking


def pending():
    with tx() as cur:
        cur.execute('SELECT id,details FROM security_alerts WHERE NOT sent ORDER BY id LIMIT 20')
        return cur.fetchall()

DEFAULT_SECURITY_CHAT_ID='-1005899686211'

def destination_id():
    return os.getenv('ADMIN_SECURITY_CHAT_ID',DEFAULT_SECURITY_CHAT_ID).strip()

def alert_sticker_id():
    with tx() as cur:
        cur.execute("SELECT valor FROM config_textos WHERE chave='security_alert_sticker'")
        row=cur.fetchone()
    return row[0] if row else ''

_delivery_lock=asyncio.Lock()
logger=logging.getLogger(__name__)

def mark_sent(ident):
    with tx() as cur:cur.execute('UPDATE security_alerts SET sent=TRUE WHERE id=%s',(ident,))

async def diagnose_destination(bot):
    destination=destination_id()
    if not destination:
        logger.error('Segurança: ADMIN_SECURITY_CHAT_ID está vazio; alertas automáticos desativados.')
        return
    try:
        chat=await bot.get_chat(int(destination))
        member=await bot.get_chat_member(chat.id,bot.id)
        logger.warning('Segurança: destino=%s tipo=%s vínculo=%s. Entrega será confirmada ao enviar um alerta.',chat.id,chat.type,member.status)
    except ChatMigrated as exc:
        logger.error('Segurança: grupo migrado. Atualize ADMIN_SECURITY_CHAT_ID para %s no servidor.',exc.new_chat_id)
    except Exception:
        logger.exception('Segurança: não foi possível consultar o grupo %s. Confira o ID e a participação do bot.',destination)

async def delivery_worker(bot):
    """Reenvia pendências mesmo sem novos cliques ou /seguranca."""
    await diagnose_destination(bot)
    while True:
        try:
            await deliver(bot)
        except Exception:
            logger.exception('Segurança: falha na fila; nova tentativa em 15 segundos.')
        await asyncio.sleep(15)

async def deliver(bot):
    destination=destination_id()
    if not destination:return
    async with _delivery_lock:
        for ident,details in await asyncio.to_thread(pending):
            if isinstance(details,str):details=json.loads(details)
            try:
                sticker=await asyncio.to_thread(alert_sticker_id)
                if sticker: await bot.send_sticker(int(destination),sticker)
                await bot.send_message(int(destination),alert_text(details),parse_mode='HTML')
            except ChatMigrated as exc:
                logger.error('Segurança: alerta %s pendente; grupo migrado. Atualize ADMIN_SECURITY_CHAT_ID para %s.',ident,exc.new_chat_id)
                break
            except Exception:
                logger.exception('Segurança: alerta %s pendente para grupo %s; envio falhou.',ident,destination);break
            await asyncio.to_thread(mark_sent,ident)
            logger.warning('Segurança: alerta %s entregue ao grupo %s.',ident,destination)

async def observe(update,ctx):
    q=update.callback_query
    if not q or not q.message or not isinstance(q.data,str):return
    try:
        result=await asyncio.to_thread(record,q,identity(q))
        if result:
            await deliver(ctx.bot)
    except Exception:
        logging.getLogger(__name__).exception('Falha no registro de cliques; conferir monitoramento')

async def report(update,ctx):
    if update.effective_user.id not in S['SUPER_ADMINS']:return
    with tx() as cur:
        cur.execute('SELECT at,user_id,details,sent FROM security_alerts ORDER BY id DESC LIMIT 200')
        rows=cur.fetchall()
    clicks,ranking=await asyncio.to_thread(diagnostics)
    header='🫧 <b>Radar Ecco-Mix</b>\n\n<b>Cliques recebidos · últimos 15 min</b>\n'
    header+='\n'.join(f"• <code>{uid}</code> · {escape(flow)} · {escape(button[:40])}\n  {n} no período · {n3}/3 s · {n10}/10 s" for uid,username,flow,button,n,n10,n3,last in clicks) or 'Nenhum clique registrado nesse período.'
    header+='\n\n<b>Ocorrências para revisão · 24 h / 7 dias</b>\n'
    header+='\n'.join(f'• <code>{uid}</code> · {day} / {week}' for uid,day,week in ranking) or 'Nenhuma ocorrência registrada.'
    header+='\n\n<i>Contagens de solicitações recebidas; não comprovam fraude.</i>'
    await update.effective_message.reply_text(header,parse_mode='HTML')
    if not rows:
        await update.effective_message.reply_text('🛡️ Nenhum alerta registrado. Os cliques abaixo do limite aparecem no resumo acima.')
        return
    await update.effective_message.reply_text(f'🛡️ <b>Alertas de segurança</b> · {len(rows)} registros',parse_mode='HTML')
    for at,uid,details,sent in rows[:10]:
        if isinstance(details,str):details=json.loads(details)
        await update.effective_message.reply_text(alert_text(details)+f"\n📨 {'entregue' if sent else 'pendente'}",parse_mode='HTML')
    await deliver(ctx.bot)
