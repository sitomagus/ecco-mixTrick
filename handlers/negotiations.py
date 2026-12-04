"""Sessões duráveis; toda mudança de estado e estoque usa a mesma transação.

O bloqueio consultivo é exclusivo deste domínio e adquirido antes de contas,
propostas e inventário. Mantê-lo até commit evita ordens inversas de bloqueio
entre aceite, cancelamento, expiração e propostas cruzadas.
"""
import secrets
from .beta_common import tx, lock_users

LOCK = 384691725
SCHEMA = '''
CREATE TABLE IF NOT EXISTS negotiation_sessions(
 token TEXT PRIMARY KEY,kind TEXT NOT NULL,source BIGINT NOT NULL,destination BIGINT NOT NULL,
 status TEXT NOT NULL DEFAULT 'active',phase TEXT NOT NULL DEFAULT 'draft',
 expires TIMESTAMPTZ NOT NULL DEFAULT (now()+interval '15 minutes'),
 CHECK(source<>destination));
CREATE TABLE IF NOT EXISTS negotiation_participants(
 user_id BIGINT PRIMARY KEY REFERENCES usuarios(user_id) ON DELETE CASCADE,
 token TEXT NOT NULL REFERENCES negotiation_sessions(token) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS negotiation_expiry ON negotiation_sessions(expires) WHERE status='active';
ALTER TABLE trocas ADD COLUMN IF NOT EXISTS session_token TEXT;
ALTER TABLE beta_trades ADD COLUMN IF NOT EXISTS session_token TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS trocas_session ON trocas(session_token);
CREATE UNIQUE INDEX IF NOT EXISTS beta_trades_session ON beta_trades(session_token);
'''

def guard(cur):
    cur.execute("SET LOCAL lock_timeout='5s'")
    cur.execute("SET LOCAL statement_timeout='15s'")
    cur.execute('SELECT pg_advisory_xact_lock(%s)', (LOCK,))

def expire(cur):
    cur.execute("UPDATE negotiation_sessions SET status='expired' WHERE status='active' AND expires<=clock_timestamp()")
    cur.execute("DELETE FROM negotiation_participants WHERE token IN (SELECT token FROM negotiation_sessions WHERE status<>'active')")

def begin(cur, source, destination, kind):
    guard(cur)
    expire(cur)
    if source == destination: raise ValueError('Escolha outro jogador.')
    lock_users(cur, source, destination)
    cur.execute('SELECT user_id FROM negotiation_participants WHERE user_id=ANY(%s)', ([source,destination],))
    if cur.fetchone():
        raise ValueError('Um dos participantes já tem uma negociação ativa. Termine-a primeiro ou use /cancelarnegociacao. Ela expira em 15 minutos.')
    token=secrets.token_hex(16)
    cur.execute('INSERT INTO negotiation_sessions(token,kind,source,destination) VALUES(%s,%s,%s,%s)',(token,kind,source,destination))
    for uid in sorted((source,destination)):
        cur.execute('INSERT INTO negotiation_participants(user_id,token) VALUES(%s,%s)',(uid,token))
    return token

def require(cur, token, source, destination, kind):
    guard(cur)
    cur.execute('SELECT source,destination,kind,status,expires>clock_timestamp() FROM negotiation_sessions WHERE token=%s',(token,))
    row=cur.fetchone()
    if not row or row != (source,destination,kind,'active',True):
        raise ValueError('Negociação encerrada ou expirada. Abra uma nova proposta.')
    lock_users(cur,source,destination)
    cur.execute('SELECT user_id FROM negotiation_participants WHERE token=%s ORDER BY user_id',(token,))
    if [r[0] for r in cur.fetchall()] != sorted((source,destination)):
        raise ValueError('Os participantes desta negociação não estão mais disponíveis.')

def pending(cur, token, source, destination, kind):
    require(cur,token,source,destination,kind)
    cur.execute("UPDATE negotiation_sessions SET phase='pending' WHERE token=%s AND phase='draft' RETURNING token",(token,))
    if not cur.fetchone(): raise ValueError('Esta proposta já foi enviada. Aguarde a resposta.')

def finish(cur, token, status='completed'):
    guard(cur)
    cur.execute('UPDATE negotiation_sessions SET status=%s WHERE token=%s AND status=\'active\'',(status,token))
    cur.execute('DELETE FROM negotiation_participants WHERE token=%s',(token,))

def cancel(uid, token=None):
    with tx() as cur:
        guard(cur)
        expire(cur)
        cur.execute('SELECT token FROM negotiation_participants WHERE user_id=%s',(uid,))
        row=cur.fetchone()
        if not row or (token is not None and row[0]!=token):return False
        finish(cur,row[0],'cancelled')
        return True

async def command(update,ctx):
    done=cancel(update.effective_user.id)
    for key in ('tradeui','doarui','sintoniza_pick','sintoniza_quote','tradeui_search_pending','doarui_search_pending'):
        ctx.user_data.pop(key,None)
    await update.effective_message.reply_text('Negociação cancelada. Os dois participantes estão livres.' if done else 'Você não tem negociação ativa.')

async def validate_panel(update,ctx,flow,kind):
    q=update.callback_query
    try:
        if (flow.get('panel_id'),flow.get('panel_chat')) != (q.message.message_id,q.message.chat.id):
            raise ValueError('Painel antigo. Use o painel da negociação atual.')
        with tx() as cur:require(cur,flow.get('session_token'),flow['sender_id'],flow['target_id'],kind)
        return True
    except ValueError as error:
        from .transfer_safety import suspicious
        await suspicious(update,ctx,str(error))
        await q.answer(str(error),show_alert=True)
        return False
