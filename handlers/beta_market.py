"""Negociação por lotes e mercados com reservas no próprio inventário."""
import json
from html import escape
from telegram import InlineKeyboardButton as B,InlineKeyboardMarkup as K
from .beta_common import S,tx,lock_users,catalog,inventory,transfer,json_items,describe
from .beta_rules import parse_items,equivalent
from .beta_store import event

def check_trade(left,right,meta):
    if len(left)+len(right)>40:raise ValueError('Use até 40 IDs somando os dois lados da troca.')
    if not (set(left)|set(right))<=set(meta):raise ValueError('Um dos IDs não existe.')
    if not equivalent(left,right,meta):raise ValueError('Lotes não equivalentes. T1=1, T2=2, T3=4, T4=8, T5=16 pontos; SS+ troca por SS+ e eventos só do mesmo evento.')

async def trade(update,ctx):
    text=' '.join(ctx.args)
    # Sem lote, continua disponível o fluxo antigo por botões.
    if ',' not in text or ' - ' not in text:return False
    who,body=text.split(',',1);left,right=map(parse_items,body.split(' - ',1))
    target=S['_resolver_jogador'](who.strip());uid=update.effective_user.id
    if not target or target[0]==uid:raise ValueError('Escolha outro jogador cadastrado.')
    dest=target[0]
    with tx() as cur:
        lock_users(cur,uid,dest);meta={c['id']:c for c in catalog(cur)};check_trade(left,right,meta)
        for owner,items in [(uid,left),(dest,right)]:
            have=inventory(cur,owner)
            if any(have.get(cid,0)<n for cid,n in items.items()):raise ValueError('Um dos jogadores não possui todas as cópias livres.')
        cur.execute('INSERT INTO beta_trades(sender,recipient,give,want) VALUES(%s,%s,%s::jsonb,%s::jsonb) RETURNING id',(uid,dest,json.dumps(left),json.dumps(right)));tid=cur.fetchone()[0]
    await ctx.bot.send_message(dest,f"🔁 <b>Proposta #{tid}</b>\n\nVocê recebe:\n{describe(left,meta)}\n\nVocê entrega:\n{describe(right,meta)}",parse_mode='HTML',reply_markup=K([[B('Aceitar',callback_data=f'btrade|accept|{tid}'),B('Recusar',callback_data=f'btrade|reject|{tid}')]]))
    await update.effective_message.reply_text('Proposta enviada ao privado do destinatário. Nenhuma carta foi transferida ainda.')
    return True

async def callback_trade(update,ctx):
    q=update.callback_query;_,action,ident=q.data.split('|');uid=q.from_user.id
    with tx() as cur:
        cur.execute('SELECT sender,recipient,give,want,status FROM beta_trades WHERE id=%s',(int(ident),));r=cur.fetchone()
        if not r or r[1]!=uid:raise ValueError('Apenas o destinatário pode responder.')
        lock_users(cur,r[0],r[1]);cur.execute('SELECT status FROM beta_trades WHERE id=%s FOR UPDATE',(int(ident),))
        if cur.fetchone()[0]!='pending':raise ValueError('Proposta encerrada.')
        if action=='accept':
            left,right=json_items(r[2]),json_items(r[3]);meta={c['id']:c for c in catalog(cur)};check_trade(left,right,meta)
            for owner,items in [(r[0],left),(r[1],right)]:
                stock=inventory(cur,owner)
                if any(stock.get(cid,0)<n for cid,n in items.items()):raise ValueError('O estoque mudou desde a proposta. Nenhuma carta foi transferida.')
            transfer(cur,r[0],r[1],left);transfer(cur,r[1],r[0],right)
            event(cur,r[0],'trade',other=r[1],give=left,receive=right);event(cur,r[1],'trade',other=r[0],give=right,receive=left)
        cur.execute('UPDATE beta_trades SET status=%s WHERE id=%s',('accepted' if action=='accept' else 'rejected',int(ident)))
    await q.answer();await q.edit_message_text('Troca concluída.' if action=='accept' else 'Proposta recusada.')
    try:await ctx.bot.send_message(r[0],f"Proposta #{ident}: {'concluída' if action=='accept' else 'recusada'}.")
    except Exception:pass

async def market(update,ctx):
    uid=update.effective_user.id;args=ctx.args;cmd=update.effective_message.text.split()[0].split('@')[0]
    with tx() as cur:
        if cmd=='/anunciar':
            if len(args)<2:raise ValueError('Use /anunciar ID quantidade [#tag aceita]. Cartas ficam reservadas; /mercado cancelar ID remove o anúncio.')
            cid,n=int(args[0]),int(args[1]);lock_users(cur,uid);meta={c['id']:c for c in catalog(cur)}
            if n<1 or cid not in meta or inventory(cur,uid).get(cid,0)<n:raise ValueError('Quantidade indisponível.')
            accepted=' '.join(args[2:]).strip().lstrip('#')
            if len(accepted)>24 or ' ' in accepted:raise ValueError('Informe uma única #tag aceita ou deixe vazio para qualquer coleção.')
            cur.execute('INSERT INTO beta_market(owner,card,quantity,accepted) VALUES(%s,%s,%s,%s) RETURNING id',(uid,cid,n,accepted));ident=cur.fetchone()[0]
            event(cur,uid,'market_list',card=cid,quantity=n)
            text=f'Anúncio #{ident} criado. As cópias continuam no ranking, mas ficam reservadas até troca ou cancelamento.'
        elif args and args[0]=='cancelar':
            lock_users(cur,uid);cur.execute('UPDATE beta_market SET active=FALSE WHERE id=%s AND owner=%s RETURNING id',(int(args[1]),uid))
            if not cur.fetchone():raise ValueError('Anúncio não encontrado na sua conta.')
            text='Anúncio cancelado; cópias liberadas no inventário.'
        else:
            term=' '.join(args).strip();page=0
            if term and term.rsplit(' ',1)[-1].startswith('p='):
                term,pg=term.rsplit(' ',1);page=max(0,int(pg[2:])-1)
            cur.execute('''SELECT m.id,c.id,c.nome,m.quantity,m.accepted,u.apelido FROM beta_market m JOIN cartas c ON c.id=m.card
               JOIN usuarios u ON u.user_id=m.owner WHERE m.active AND m.quantity>0 AND
               (%s='' OR lower(c.nome) LIKE lower(%s) OR c.id::text=%s) ORDER BY m.id DESC LIMIT 16 OFFSET %s''',(term,'%'+term+'%',term,page*15));rows=cur.fetchall()
            text='🌐 <b>Central de Trocas</b>\n\n'+'\n'.join(f"• Anúncio #{r[0]} · carta #{r[1]} {escape(r[2][:48])} · {r[3]}x · {escape((r[5] or 'Mixer')[:32])} · aceita {escape('#'+r[4] if r[4] else 'qualquer coleção')}" for r in rows[:15])
            text+='\n\n/mtrocar anúncio, IDxquantidade - IDxquantidade\nEx.: /mtrocar 14, 699x2 - 700\n/anunciar ID quantidade [#tag aceita]'
            if len(rows)>15:text+=f'\nPróxima: /mbuscar {term} p={page+2}'
    await update.effective_message.reply_text(text,parse_mode='HTML')

async def market_trade(update,ctx):
    ident,body=' '.join(ctx.args).split(',',1);left,right=map(parse_items,body.split(' - ',1));uid=update.effective_user.id
    if len(right)!=1:raise ValueError('Cada troca automática usa um único anúncio e seu ID anunciado.')
    with tx() as cur:
        cur.execute('SELECT owner FROM beta_market WHERE id=%s',(int(ident),));owner=cur.fetchone()
        if not owner or owner[0]==uid:raise ValueError('Escolha um anúncio de outro jogador.')
        lock_users(cur,uid,owner[0]);cur.execute('SELECT card,quantity,accepted,active FROM beta_market WHERE id=%s FOR UPDATE',(int(ident),));listing=cur.fetchone()
        cid,n=next(iter(right.items()))
        if not listing or not listing[3] or cid!=listing[0] or n>listing[1]:raise ValueError('Anúncio sem esse estoque.')
        meta={c['id']:c for c in catalog(cur)};check_trade(left,right,meta)
        if listing[2] and any(listing[2].casefold() not in [t.casefold() for t in meta[c]['tags']] for c in left):raise ValueError('O lojista não autorizou as tags dessas cartas.')
        # Libera somente as cópias negociadas antes de retirá-las da reserva.
        cur.execute('UPDATE beta_market SET quantity=quantity-%s,active=(quantity>%s) WHERE id=%s',(n,n,int(ident)))
        transfer(cur,uid,owner[0],left);transfer(cur,owner[0],uid,right)
        event(cur,uid,'market_trade',other=owner[0],give=left,receive=right);event(cur,owner[0],'market_trade',other=uid,give=right,receive=left)
    await update.effective_message.reply_text('Troca automática concluída conforme as condições autorizadas pelo lojista.')
