"""Loja por nomes, confirmação de operações e preços calculados no servidor."""
import secrets as _secrets
from handlers.shop_rules import MIX_PRICE, SALE_PRICES, EVENT_SALE_PRICE, sale_value, sale_plan
from handlers.emoji_rules import tier_button, send_with_emoji_fallback


def bind_namespace(namespace):
    globals().update({k:v for k,v in namespace.items() if not k.startswith('__')})


__all__=['cmd_loja','callback_loja','handler_loja_texto','handler_loja_comando']
_FIELDS=('id','name','tier','event_id','event_name','quantity','uses_tiers','category','sub','group')


def _money(value):return f'{int(value):,}'.replace(',','.')


def _text(key,**values):return renderizar_template(obter_texto_publico(key),**values)


def _button(flow,label,action):
    return InlineKeyboardButton(label,callback_data=f"loja|{flow['token']}|{action}")


async def _show(target,context,text,buttons):
    markup=InlineKeyboardMarkup(buttons)
    query=target if hasattr(target,'edit_message_text') else None
    if query:
        result=await send_with_emoji_fallback(query.edit_message_text,text=text,parse_mode='HTML',reply_markup=markup)
        mid=getattr(result,'message_id',None) or getattr(query.message,'message_id',None)
    else:
        result=await send_with_emoji_fallback(target.reply_text,text=text,parse_mode='HTML',reply_markup=markup)
        mid=getattr(result,'message_id',None)
    if mid:context.user_data['shop']['message']=mid


def _wallet(uid):
    conn=get_db();cur=conn.cursor()
    try:
        cur.execute('SELECT aqua_coins,giros_restantes FROM usuarios WHERE user_id=%s',(uid,))
        return cur.fetchone() or (0,0)
    finally:cur.close();conn.close()


def _rows(cur,uid,ids=None,anchor=None):
    where='';params=[uid]
    if ids is not None:where=' AND c.id=ANY(%s)';params.append(ids)
    elif anchor is not None:
        where=' AND LOWER(TRIM(c.nome))=LOWER(TRIM((SELECT nome FROM cartas WHERE id=%s)))';params.append(anchor)
    cur.execute("""SELECT c.id,c.nome,c.tier,c.event_id,e.nome,SUM(i.quantidade),
        ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id),cat.nome,s.nome,ss.nome
        FROM inventario i JOIN cartas c ON c.id=i.carta_id JOIN categorias cat ON cat.id=c.categoria_id
        LEFT JOIN subcategorias s ON s.id=c.subcategoria_id LEFT JOIN subsubcategorias ss ON ss.id=c.subsubcategoria_id
        LEFT JOIN eventos e ON e.id=c.event_id WHERE i.user_id=%s AND i.quantidade>0"""+where+" GROUP BY c.id,e.nome,cat.nome,s.nome,ss.nome ORDER BY c.tier,c.id",tuple(params))
    rows=[dict(zip(_FIELDS,row)) for row in cur.fetchall()]
    cur.execute('SELECT card,SUM(quantity) FROM beta_market WHERE owner=%s AND active GROUP BY card',(uid,))
    reserved=dict(cur.fetchall())
    for row in rows:row['quantity']-=reserved.get(row['id'],0)
    return [row for row in rows if row['quantity']>0]


def _inventory(uid,ids=None,anchor=None):
    conn=get_db();cur=conn.cursor()
    try:return _rows(cur,uid,ids,anchor)
    finally:cur.close();conn.close()


async def _home(target,context):
    f=context.user_data['shop'];f.update(stage='menu');f.pop('quote',None)
    coins,mixes=_wallet(f['uid'])
    table='\n'.join(f"{obter_emoji_tier(t)} {TIERS_CONFIG[t]['curto']} — <b>{_money(value)}</b>" for t,value in SALE_PRICES.items())
    table+=f'\n🎄 Evento — <b>{EVENT_SALE_PRICE}</b>'
    await _show(target,context,_text('loja_menu',saldo=_money(coins),giros=_money(mixes),tabela=table,preco_mix=MIX_PRICE),
        [[_button(f,'💿 Vender cartas','sell'),_button(f,'🎲 Comprar mixes','buy')]])


async def cmd_loja(update,context):
    user=update.effective_user
    if not user or not update.effective_message:return
    verificar_usuario(user.id,user.username)
    for key in ('loja_owner','loja_search_pending','loja_custom_pending','loja_sale_cards','loja_sale_name'):
        context.user_data.pop(key,None)
    context.user_data['shop']={'token':_secrets.token_hex(4),'uid':user.id,'chat':update.effective_chat.id,'stage':'menu'}
    await _home(update.effective_message,context)


async def _search_prompt(target,context):
    f=context.user_data['shop'];f['stage']='search';f.pop('quote',None)
    await _show(target,context,_text('loja_venda_prompt'),[
        [_button(f,'📂 Navegar pelo inventário','names|0')],[_button(f,'⬅️ Voltar à loja','home')]])


async def _names(target,context,search='',page=0):
    f=context.user_data['shop'];f.update(stage='names',search=search)
    conn=get_db();cur=conn.cursor()
    try:
        pattern='%'+search+'%'
        cur.execute("""SELECT MIN(c.id),MIN(c.nome),SUM(i.quantidade),COUNT(DISTINCT c.id)
            FROM inventario i JOIN cartas c ON c.id=i.carta_id
            WHERE i.user_id=%s AND i.quantidade>0 AND c.nome ILIKE %s
            GROUP BY LOWER(TRIM(c.nome)) ORDER BY LOWER(MIN(c.nome))""",(f['uid'],pattern))
        rows=cur.fetchall()
    finally:cur.close();conn.close()
    if len(rows)==1 and search:return await _versions(target,context,rows[0][0])
    pages=max(1,(len(rows)+7)//8);page=max(0,min(page,pages-1))
    buttons=[[_button(f,f'{name[:35]} · {_money(qty)} cópias',f'name|{cid}')] for cid,name,qty,_ in rows[page*8:page*8+8]]
    if pages>1:
        nav=[]
        if page:nav.append(_button(f,'⬅️',f'names|{page-1}'))
        nav.append(_button(f,f'{page+1}/{pages}','noop'))
        if page+1<pages:nav.append(_button(f,'➡️',f'names|{page+1}'))
        buttons.append(nav)
    buttons.extend([[_button(f,'🔎 Pesquisar outro nome','sell')],[_button(f,'⬅️ Loja','home')]])
    if not rows:f['stage']='search'
    text='💿 <b>Seus nomes reunidos</b>\n\nEscolha um nome para ver suas versões.' if rows else _text('loja_busca_vazia',busca=esc(search or 'inventário'))
    await _show(target,context,text,buttons)


async def _versions(target,context,anchor,page=0):
    f=context.user_data['shop'];cards=_inventory(f['uid'],anchor=anchor)
    if not cards:return await _search_prompt(target,context)
    f.update(stage='versions',anchor=anchor);f.pop('quote',None)
    pages=max(1,(len(cards)+7)//8);page=max(0,min(page,pages-1));buttons=[]
    for card in cards[page*8:page*8+8]:
        cb=f"loja|{f['token']}|card|{card['id']}"
        label=f"#{card['id']} · {card['quantity']}x · {_money(sale_value(card['tier'],card['event_id'],card['uses_tiers']))} EC/cópia"
        if card['event_id'] is not None:
            button=InlineKeyboardButton(f"🎄 {card['event_name']} · {label}",callback_data=cb)
        elif not card['uses_tiers']:button=InlineKeyboardButton('🃏 Unitário · '+label,callback_data=cb)
        else:button=tier_button(label,card['tier'],cb,obter_emoji_tier(card['tier']),obter_versao_textos_publicos())
        buttons.append([button])
    if pages>1:
        nav=[]
        if page:nav.append(_button(f,'⬅️',f'name|{anchor}|{page-1}'))
        nav.append(_button(f,f'{page+1}/{pages}','noop'))
        if page+1<pages:nav.append(_button(f,'➡️',f'name|{anchor}|{page+1}'))
        buttons.append(nav)
    common=[c for c in cards if c['event_id'] is None and (not c['uses_tiers'] or c['tier']!=6)]
    if len(common)>1:buttons.append([_button(f,'📦 Selecionar todos os tiers comuns','bulk')])
    buttons.extend([[_button(f,'🔎 Outro nome','sell'),_button(f,'⬅️ Loja','home')]])
    await _show(target,context,f"💿 <b>{esc(cards[0]['name'])}</b>\n\nEscolha a versão. O valor mostrado é por cópia.\nSS+ e eventos são vendidos individualmente, fora do lote comum.",buttons)


async def _quantities(target,context,cards):
    f=context.user_data['shop']
    if not cards:return await _search_prompt(target,context)
    f.update(stage='quantity',ids=[c['id'] for c in cards],name=cards[0]['name']);f.pop('quote',None)
    total=sum(int(c['quantity']) for c in cards)
    details=[]
    for c in cards[:12]:
        version=c['event_name'] or (TIERS_CONFIG[c['tier']]['curto'] if c['uses_tiers'] else 'Unitário')
        details.append(f"#{c['id']} · {esc(version)} · {c['quantity']}x · <b>{_money(sale_value(c['tier'],c['event_id'],c['uses_tiers']))} EC/cópia</b>")
    if len(cards)>1:details.append('A quantidade é distribuída do tier mais baixo para o mais alto.')
    buttons=[[_button(f,str(n),f'qty|{n}') for n in (1,5,10) if n<=total]]
    if not buttons[0]:buttons=[]
    buttons.extend([[_button(f,f'Todas as cópias ({_money(total)})',f'qty|{total}')],
                    [_button(f,'✏️ Digitar quantidade','sellcustom')],[_button(f,'⬅️ Versões',f"name|{f['anchor']}")]])
    await _show(target,context,_text('loja_venda_quantidade',carta=esc(f['name']),detalhes='\n'.join(details),quantidade=_money(total)),buttons)


async def _sale_preview(target,context,quantity):
    f=context.user_data['shop'];cards=_inventory(f['uid'],ids=f.get('ids',[]))
    try:plan,total=sale_plan(cards,quantity)
    except ValueError as exc:
        await _show(target,context,esc(str(exc)),[[_button(f,'⬅️ Voltar','selected')]])
        return
    nonce=_secrets.token_hex(4)
    f.update(stage='sellconfirm',quote={'token':nonce,'plan':plan,'total':total,'quantity':quantity})
    items='\n'.join(f"• #{c['id']} {esc(c['name'])} · {esc(c['label'])} · {c['quantity']}x = {_money(c['quantity']*c['unit'])} EC" for c in plan)
    await _show(target,context,_text('loja_venda_confirmacao',itens=items,quantidade=_money(quantity),recebido=_money(total)),
        [[_button(f,'✅ Confirmar venda','sellconfirm|'+nonce)],[_button(f,'⬅️ Alterar quantidade','selected'),_button(f,'Cancelar','home')]])


def _sell(uid,quote):
    conn=get_db();cur=conn.cursor()
    try:
        cur.execute('SELECT user_id FROM usuarios WHERE user_id=%s FOR UPDATE',(uid,))
        if not cur.fetchone():conn.rollback();return None
        ids=[p['id'] for p in quote['plan']]
        cur.execute('SELECT id FROM inventario WHERE user_id=%s AND carta_id=ANY(%s) ORDER BY id FOR UPDATE',(uid,ids))
        cur.fetchall();current={c['id']:c for c in _rows(cur,uid,ids=ids)}
        for entry in quote['plan']:
            card=current.get(entry['id'])
            if not card or card['quantity']<entry['quantity'] or sale_value(card['tier'],card['event_id'],card['uses_tiers'])!=entry['unit']:
                conn.rollback();return None
        for entry in quote['plan']:
            if not _retirar_inventario(cur,uid,entry['id'],entry['quantity']):conn.rollback();return None
        total=sum(p['quantity']*p['unit'] for p in quote['plan'])
        cur.execute('UPDATE usuarios SET aqua_coins=COALESCE(aqua_coins,0)+%s WHERE user_id=%s RETURNING aqua_coins',(total,uid))
        balance=cur.fetchone()[0]
        from handlers.beta_store import event
        event(cur,uid,'sale',coins=total,cards=quote['plan'])
        conn.commit();return balance
    except Exception:conn.rollback();raise
    finally:cur.close();conn.close()


async def _buy_menu(target,context):
    f=context.user_data['shop'];f['stage']='buy';f.pop('quote',None)
    coins,_=_wallet(f['uid']);maximum=coins//MIX_PRICE
    buttons=[[_button(f,f"{n} {'mix' if n==1 else 'mixes'} · {_money(n*MIX_PRICE)} EC",f'buyqty|{n}') for n in (1,5,10) if n<=maximum]]
    if not buttons[0]:buttons=[]
    if maximum:
        buttons.extend([[_button(f,'✏️ Digitar quantidade','buycustom'),_button(f,f'Máximo ({maximum})',f'buyqty|{maximum}')]])
    buttons.append([_button(f,'⬅️ Loja','home')])
    text=_text('loja_compra_prompt',preco_mix=MIX_PRICE,saldo=_money(coins),max_giros=maximum)
    if not maximum:text+='\n\nVenda cartas para completar seu saldo.'
    await _show(target,context,text,buttons)


async def _buy_preview(target,context,quantity):
    f=context.user_data['shop'];coins,_=_wallet(f['uid']);cost=quantity*MIX_PRICE
    if quantity<1 or cost>coins:
        await _show(target,context,'Saldo insuficiente para essa quantidade.',[[_button(f,'⬅️ Voltar','buy')]]);return
    nonce=_secrets.token_hex(4);f.update(stage='buyconfirm',quote={'token':nonce,'quantity':quantity})
    await _show(target,context,_text('loja_compra_confirmacao',quantidade=quantity,preco=_money(cost),saldo_depois=_money(coins-cost)),
        [[_button(f,'✅ Confirmar compra','buyconfirm|'+nonce)],[_button(f,'⬅️ Alterar quantidade','buy'),_button(f,'Cancelar','home')]])


def _buy(uid,quantity):
    if quantity<1:return None
    conn=get_db();cur=conn.cursor()
    try:
        cur.execute('SELECT aqua_coins,giros_restantes FROM usuarios WHERE user_id=%s FOR UPDATE',(uid,))
        row=cur.fetchone()
        if not row or row[0]<quantity*MIX_PRICE:conn.rollback();return None
        balance=row[0]-quantity*MIX_PRICE;mixes=row[1]+quantity
        cur.execute('UPDATE usuarios SET aqua_coins=%s,giros_restantes=%s WHERE user_id=%s',(balance,mixes,uid))
        from handlers.beta_store import event
        event(cur,uid,'mix_purchase',quantity=quantity,coins=-quantity*MIX_PRICE)
        conn.commit();return balance,mixes
    except Exception:conn.rollback();raise
    finally:cur.close();conn.close()


async def callback_loja(update,context):
    q=update.callback_query;f=context.user_data.get('shop');parts=q.data.split('|')
    if not f or len(parts)<3 or parts[1]!=f['token'] or f['uid']!=q.from_user.id or f['chat']!=update.effective_chat.id or (f.get('message') and f['message']!=q.message.message_id):
        await q.answer('Abra /loja para usar um menu atualizado.',show_alert=True);return
    await q.answer();action=parts[2]
    try:
        if action=='noop':return
        if action=='home':return await _home(q,context)
        if action=='sell':return await _search_prompt(q,context)
        if action=='names':return await _names(q,context,f.get('search',''),int(parts[3]))
        if action=='name':return await _versions(q,context,int(parts[3]),int(parts[4]) if len(parts)>4 else 0)
        if action=='card':return await _quantities(q,context,_inventory(f['uid'],ids=[int(parts[3])]))
        if action=='bulk':
            cards=[c for c in _inventory(f['uid'],anchor=f['anchor']) if c['event_id'] is None and (not c['uses_tiers'] or c['tier']!=6)]
            return await _quantities(q,context,cards)
        if action=='selected':return await _quantities(q,context,_inventory(f['uid'],ids=f.get('ids',[])))
        if action=='qty' and f['stage']=='quantity':return await _sale_preview(q,context,int(parts[3]))
        if action=='sellcustom' and f['stage']=='quantity':
            cards=_inventory(f['uid'],ids=f['ids']);maximum=sum(c['quantity'] for c in cards);f['stage']='sellqty'
            return await _show(q,context,_text('loja_custom_prompt',maximo=maximum),[[_button(f,'⬅️ Voltar','selected')]])
        if action=='buy':return await _buy_menu(q,context)
        if action=='buyqty' and f['stage']=='buy':return await _buy_preview(q,context,int(parts[3]))
        if action=='buycustom' and f['stage']=='buy':
            coins,_=_wallet(f['uid']);f['stage']='buyqty'
            return await _show(q,context,_text('loja_compra_custom',maximo=coins//MIX_PRICE,preco_mix=MIX_PRICE),[[_button(f,'⬅️ Voltar','buy')]])
        if action in ('sellconfirm','buyconfirm'):
            quote=f.get('quote')
            if f['stage']!=action or not quote or quote['token']!=parts[3]:return
            # Consome a confirmação antes de qualquer outro await ou operação duplicada.
            f['stage']='result';f.pop('quote',None)
            if action=='sellconfirm':
                balance=_sell(f['uid'],quote)
                text=('As cartas ou quantidades mudaram. Revise a venda novamente.' if balance is None else
                      _text('loja_vendido',quantidade=_money(quote['quantity']),recebido=_money(quote['total']),saldo=_money(balance)))
            else:
                result=_buy(f['uid'],quote['quantity'])
                text=('Seu saldo mudou. Revise a compra novamente.' if result is None else
                      _text('loja_comprado',quantidade=quote['quantity'],preco=_money(quote['quantity']*MIX_PRICE),saldo=_money(result[0]),giros=_money(result[1])))
            return await _show(q,context,text,[[_button(f,'💿 Vender mais','sell'),_button(f,'🎲 Comprar mixes','buy')],[_button(f,'⬅️ Loja','home')]])
    except (ValueError,IndexError,KeyError):
        return await _home(q,context)


async def handler_loja_texto(update,context):
    f=context.user_data.get('shop');msg=update.effective_message
    if not f or f['uid']!=update.effective_user.id or f['chat']!=update.effective_chat.id or f['stage'] not in ('search','sellqty','buyqty'):return False
    text=(msg.text or '').strip()
    if text.casefold() in ('cancelar','cancel'):
        await _home(msg,context);return True
    if f['stage']=='search':
        if text.lstrip('#').isdigit():
            cid=int(text.lstrip('#'));cards=_inventory(f['uid'],ids=[cid])
            if cards:f['anchor']=cid;await _quantities(msg,context,cards)
            else:await _show(msg,context,'Essa carta não está no seu inventário.',[[_button(f,'🔎 Tentar outro nome','sell'),_button(f,'⬅️ Loja','home')]])
        else:await _names(msg,context,text[:120])
    else:
        if not text.isdecimal() or len(text)>9 or int(text)<1:
            await msg.reply_text('Envie somente um número inteiro maior que zero.');return True
        if f['stage']=='sellqty':await _sale_preview(msg,context,int(text))
        else:await _buy_preview(msg,context,int(text))
    return True


async def handler_loja_comando(update,context):
    f=context.user_data.get('shop')
    if not f or f['chat']!=update.effective_chat.id:return
    command=(update.effective_message.text or '').split()[0].split('@')[0].casefold()
    if command in ('/cancel','/cancelar'):
        await _home(update.effective_message,context);raise ApplicationHandlerStop
    # Outros comandos saem da entrada de texto da loja sem capturar o próximo texto.
    f['stage']='menu';f.pop('quote',None)
