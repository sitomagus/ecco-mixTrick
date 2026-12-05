"""Recibos persistentes na mesma transação da transferência."""
import hashlib,json
SCHEMA="""
CREATE TABLE IF NOT EXISTS transfer_receipts(
 operation TEXT PRIMARY KEY,user_id BIGINT NOT NULL,kind TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now());
"""

def operation_key(kind,uid,chat,message):
    return hashlib.sha256(f'{kind}:{uid}:{chat}:{message}'.encode()).hexdigest()

def claim(cur,key,uid,kind):
    cur.execute('INSERT INTO transfer_receipts(operation,user_id,kind) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING RETURNING operation',(key,uid,kind))
    return bool(cur.fetchone())

async def suspicious(update,ctx,reason):
    from .security_log import identity,deliver
    import asyncio
    from datetime import datetime,timezone
    q=update.callback_query
    if not q:
        from types import SimpleNamespace
        msg=update.effective_message
        if not msg:return
        q=SimpleNamespace(from_user=update.effective_user,message=msg,
            data=(msg.text or '/negociacao').split()[0],id='command')
    if not q.message:return
    flow,action,operation,button=identity(q)
    details=dict(user=q.from_user.id,username=q.from_user.username or '',flow=flow,action=action,
        operation=operation,button=button,chat=q.message.chat.id,message=q.message.message_id,
        clicks_10s=0,same_button_3s=0,observed_at=datetime.now(timezone.utc).isoformat(),reason=reason,
        status='Tentativa bloqueada; nenhuma nova transferência por esta solicitação.')
    try:
        if await asyncio.to_thread(record_blocked,details):
            ctx.application.create_task(deliver(ctx.bot))
    except Exception:
        import logging
        logging.getLogger(__name__).exception('Falha ao registrar tentativa bloqueada')

def record_blocked(details):
    from .beta_common import tx
    with tx() as cur:
        # Consultas ficam fora do laço de respostas do Telegram.
        cur.execute('SELECT pg_advisory_xact_lock(%s)',(details['user'],))
        cur.execute("SELECT 1 FROM security_alerts WHERE user_id=%s AND details->>'operation'=%s AND details->>'reason'=%s AND at>=now()-interval '10 seconds' LIMIT 1",(details['user'],details['operation'],details['reason']))
        if cur.fetchone():return False
        cur.execute("""SELECT COUNT(*),COUNT(*) FILTER(WHERE operation=%s AND at>=now()-interval '3 seconds')
          FROM security_clicks WHERE user_id=%s AND at>=now()-interval '10 seconds'""",(details['operation'],details['user']))
        details['clicks_10s'],details['same_button_3s']=cur.fetchone()
        cur.execute('INSERT INTO security_alerts(user_id,details) VALUES(%s,%s::jsonb)',(details['user'],json.dumps(details)))
        return True

def atomic_donation(source,destination,cid,quantity,key,session_token):
    from .beta_common import tx,lock_users,S
    from .beta_store import event
    if source==destination or quantity<1:raise ValueError('Doação inválida.')
    with tx() as cur:
        from .negotiations import require,finish
        require(cur,session_token,source,destination,'donation')
        if not claim(cur,key,source,'donation'):return None
        cur.execute('SELECT nome,event_id FROM cartas WHERE id=%s',(cid,));card=cur.fetchone()
        if not card or card[1] is not None:raise ValueError('Carta indisponível para doação.')
        if not S['_retirar_inventario'](cur,source,cid,quantity):raise ValueError('Você não tem essa quantidade livre.')
        S['_adicionar_inventario'](cur,destination,cid,quantity)
        event(cur,source,'donation',other=destination,card=cid,quantity=quantity,operation=key)
        event(cur,destination,'donation_received',other=source,card=cid,quantity=quantity,operation=key)
        finish(cur,session_token)
        return card[0]

def atomic_legacy_trade(ident,actor,action):
    from .beta_common import tx,catalog,S
    from .beta_market import check_trade
    from .beta_store import event
    from .negotiations import guard,require,finish
    with tx() as cur:
        guard(cur)
        cur.execute('SELECT remetente_id,destinatario_id,carta_oferecida_id,carta_pedida_id,status,origin_chat_id,session_token FROM trocas WHERE id=%s FOR UPDATE',(ident,))
        row=cur.fetchone()
        if not row or row[4]!='pendente':raise ValueError('Essa troca já foi encerrada.')
        source,dest,give,want,_,origin,token=row
        if actor!=dest:raise ValueError('Apenas o destinatário pode responder à proposta.')
        require(cur,token,source,dest,'trade')
        if action not in ('aceitar','recusar'):raise ValueError('Ação inválida.')
        status='recusada'
        if action=='aceitar':
            check_trade({give:1},{want:1},{c['id']:c for c in catalog(cur)})
            # Ambos os débitos são anteriores a qualquer crédito, mesmo para IDs iguais.
            if not S['_retirar_inventario'](cur,source,give,1) or not S['_retirar_inventario'](cur,dest,want,1):
                raise ValueError('Falta uma das cartas livres. Nenhuma carta foi transferida; cancele ou aguarde expirar.')
            S['_adicionar_inventario'](cur,dest,give,1)
            S['_adicionar_inventario'](cur,source,want,1)
            event(cur,source,'trade',other=dest,give={give:1},receive={want:1})
            event(cur,dest,'trade',other=source,give={want:1},receive={give:1})
            status='aceita'
        cur.execute('UPDATE trocas SET status=%s WHERE id=%s',(status,ident))
        finish(cur,token,'completed' if status=='aceita' else 'cancelled')
        return source,dest,origin,status
