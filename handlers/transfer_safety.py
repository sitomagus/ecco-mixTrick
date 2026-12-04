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
    from .beta_common import tx
    from datetime import datetime,timezone
    q=update.callback_query
    if not q or not q.message:return
    flow,action,operation,button=identity(q)
    details=dict(user=q.from_user.id,username=q.from_user.username or '',flow=flow,action=action,
        operation=operation,button=button,chat=q.message.chat.id,message=q.message.message_id,
        clicks_10s=0,same_button_3s=0,observed_at=datetime.now(timezone.utc).isoformat(),reason=reason,
        status='Tentativa bloqueada; nenhuma nova transferência por esta solicitação.')
    try:
        with tx() as cur:
            # Um alerta por operação/motivo evita inundação de replays.
            cur.execute('SELECT pg_advisory_xact_lock(%s)',(q.from_user.id,))
            cur.execute("SELECT 1 FROM security_alerts WHERE user_id=%s AND details->>'operation'=%s AND details->>'reason'=%s LIMIT 1",(q.from_user.id,operation,reason))
            if cur.fetchone():return
            cur.execute('INSERT INTO security_alerts(user_id,details) VALUES(%s,%s::jsonb)',(q.from_user.id,json.dumps(details)))
        ctx.application.create_task(deliver(ctx.bot))
    except Exception:
        import logging
        logging.getLogger(__name__).exception('Falha ao registrar tentativa bloqueada')

def atomic_donation(source,destination,cid,quantity,key):
    from .beta_common import tx,lock_users,S
    from .beta_store import event
    if source==destination or quantity<1:raise ValueError('Doação inválida.')
    with tx() as cur:
        lock_users(cur,source,destination)
        if not claim(cur,key,source,'donation'):return None
        cur.execute('SELECT nome,event_id FROM cartas WHERE id=%s',(cid,));card=cur.fetchone()
        if not card or card[1] is not None:raise ValueError('Carta indisponível para doação.')
        if not S['_retirar_inventario'](cur,source,cid,quantity):raise ValueError('Você não tem essa quantidade livre.')
        S['_adicionar_inventario'](cur,destination,cid,quantity)
        event(cur,source,'donation',other=destination,card=cid,quantity=quantity,operation=key)
        event(cur,destination,'donation_received',other=source,card=cid,quantity=quantity,operation=key)
        return card[0]
