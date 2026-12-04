"""Configuração hierárquica de tiers e cadastro das pendências Tier 1."""
from handlers.editor_media import leave_panel as _leave_panel
import secrets
import time
from types import SimpleNamespace
from telegram.ext import ApplicationHandlerStop
from handlers.tier_rules import name_key, effective

__all__ = ['callback_tiercfg', 'handler_tier_pending_media']


def bind_namespace(namespace):
    globals().update({k: v for k, v in namespace.items() if not k.startswith('__')})


def _scope(cur, kind, ident):
    if kind == 'cat':
        cur.execute('SELECT id,nome FROM categorias WHERE id=%s', (ident,))
        row = cur.fetchone()
        return dict(kind=kind, id=ident, key=f'cat:{ident}', cat=row[0], sub=None, ss=None, name='', label=row[1]) if row else None
    if kind == 'sub':
        cur.execute('SELECT categoria_id,id,nome FROM subcategorias WHERE id=%s', (ident,))
        row = cur.fetchone()
        return dict(kind=kind, id=ident, key=f'sub:{ident}', cat=row[0], sub=row[1], ss=None, name='', label=row[2]) if row else None
    if kind == 'ss':
        cur.execute('SELECT s.categoria_id,s.id,ss.id,ss.nome FROM subsubcategorias ss JOIN subcategorias s ON s.id=ss.subcategoria_id WHERE ss.id=%s', (ident,))
        row = cur.fetchone()
        return dict(kind=kind, id=ident, key=f'ss:{ident}', cat=row[0], sub=row[1], ss=row[2], name='', label=row[3]) if row else None
    cur.execute('SELECT categoria_id,subcategoria_id,subsubcategoria_id,nome,event_id FROM cartas WHERE id=%s', (ident,))
    row = cur.fetchone()
    if not row or row[4] is not None:
        return None
    return dict(kind='name', id=ident, key=name_key(*row[:4]), cat=row[0], sub=row[1], ss=row[2], name=row[3], label=row[3])


def _cards(cur, scope):
    fields = {'cat': 'c.categoria_id', 'sub': 'c.subcategoria_id', 'ss': 'c.subsubcategoria_id'}
    where = fields.get(scope['kind'])
    if where:
        clause, args = f'{where}=%s', (scope['id'],)
    else:
        clause = 'c.categoria_id=%s AND c.subcategoria_id IS NOT DISTINCT FROM %s AND c.subsubcategoria_id IS NOT DISTINCT FROM %s AND LOWER(TRIM(c.nome))=LOWER(TRIM(%s))'
        args = (scope['cat'], scope['sub'], scope['ss'], scope['name'])
    cur.execute(f'''SELECT c.id,c.nome,c.tier,c.categoria_id,cat.nome,c.subcategoria_id,s.nome,c.subsubcategoria_id,ss.nome
        FROM cartas c JOIN categorias cat ON cat.id=c.categoria_id
        LEFT JOIN subcategorias s ON s.id=c.subcategoria_id LEFT JOIN subsubcategorias ss ON ss.id=c.subsubcategoria_id
        WHERE c.event_id IS NULL AND {clause} ORDER BY c.id''', args)
    return cur.fetchall()


def _groups(rows):
    groups = {}
    for r in rows:
        key = name_key(r[3], r[5], r[7], r[1])
        group = groups.setdefault(key, dict(key=key, name=r[1], cat=r[3], cat_name=r[4], sub=r[5], sub_name=r[6], ss=r[7], ss_name=r[8], ids=[], has_t1=False))
        group['ids'].append(r[0])
        group['has_t1'] |= r[2] == 1
    return list(groups.values())


async def _show(target, text, buttons):
    markup = InlineKeyboardMarkup(buttons)
    if hasattr(target, 'edit_message_text'):
        await _leave_panel(target,text,parse_mode='HTML',reply_markup=markup)
    else:
        await target.reply_text(text, parse_mode='HTML', reply_markup=markup)


async def _preview(target, context):
    state = context.user_data['tier_conversion']
    conn = get_db(); cur = conn.cursor()
    rows = _cards(cur, state['scope'])
    cur.close(); conn.close()
    missing = [g for g in _groups(rows) if not g['has_t1']]
    state['rows'] = rows
    state['missing'] = missing
    state['token'] = secrets.token_hex(6)
    state['expires'] = time.time() + 3600
    if missing:
        names = '\n'.join('• ' + esc(g['name']) + ' · ' + esc(' › '.join(v for v in [g['cat_name'],g['sub_name'],g['ss_name']] if v)) for g in missing[:12])
        extra = f"\n… e mais {len(missing)-12} nomes." if len(missing)>12 else ''
        await _show(target, f"⚠️ <b>Falta Tier 1 para concluir</b>\n\n{names}{extra}\n\nCadastre o Tier 1 de todos os nomes pendentes. Nenhuma carta será apagada enquanto houver pendências. Depois, você revisará a confirmação novamente.", [[InlineKeyboardButton('➕ Cadastrar pendentes agora', callback_data=f"tiercfg|pending|{state['session']}")], [InlineKeyboardButton('Cancelar', callback_data=f"tiercfg|cancel|{state['session']}")]])
        return
    keep = sum(r[2] == 1 for r in rows)
    delete = len(rows) - keep
    text = f"⚠️ <b>Confirmar mudança para unitário</b>\n\n📂 <b>{esc(state['scope']['label'])}</b>\nTodos os nomes têm Tier 1 cadastrado.\n\n<blockquote>• O conjunto passa a ser unitário.\n• Cada nome mantém sua carta {obter_emoji_tier(1)} Tier 1.\n• As versões Tier 2 a SS+ serão apagadas, incluindo cópias nos inventários e dados associados.\n• Depois, você poderá liberar tiers novamente para um nome específico.</blockquote>\n\nSerão mantidas <b>{keep}</b> cartas e excluídas <b>{delete}</b> versões. Cartas de eventos não são alteradas.\n\nEssa exclusão não pode ser desfeita pelo bot."
    await _show(target, text, [[InlineKeyboardButton('Confirmar mudança', callback_data=f"tiercfg|confirm|{state['token']}")], [InlineKeyboardButton('Cancelar', callback_data=f"tiercfg|cancel|{state['session']}")]])


async def _ask_pending(target, context):
    state = context.user_data['tier_conversion']
    conn = get_db(); cur = conn.cursor(); rows = _cards(cur, state['scope']); cur.close(); conn.close()
    missing = [g for g in _groups(rows) if not g['has_t1']]
    if not missing:
        context.user_data.pop('tier_pending_upload', None)
        await _preview(target, context)
        return
    g = missing[0]
    context.user_data['tier_pending_upload'] = g
    context.user_data['tier_pending_chat'] = state['chat_id']
    path = ' › '.join(v for v in [g['cat_name'],g['sub_name'],g['ss_name']] if v)
    await _show(target, f"{obter_emoji_tier(1)} <b>Cadastrar {esc(g['name'])} · Tier 1</b>\n📂 {esc(path)}\n\nRestam <b>{len(missing)}</b> nomes sem Tier 1. Envie a foto ou GIF.\nApós salvar, passo automaticamente para o próximo. Digite /cancelar para interromper; nenhuma conversão será aplicada.", [[InlineKeyboardButton('↩️ Refazer foto anterior', callback_data='redofoto|start')], [InlineKeyboardButton('Cancelar', callback_data=f"tiercfg|cancel|{state['session']}")]])


async def callback_tiercfg(update, context):
    q = update.callback_query
    if not tem_permissao(q.from_user.id,'cartas'):
        await q.answer('Você precisa da permissão de cartas.',show_alert=True); return
    p = q.data.split('|'); action = p[1]
    if action in ('cancel','existing','future','pending'):
        session=context.user_data.get('tier_conversion',{})
        if len(p)<3 or p[2]!=session.get('session') or session.get('chat_id')!=update.effective_chat.id:
            await q.answer('Este menu expirou. Abra a configuração novamente.',show_alert=True);return
    if action == 'cancel':
        context.user_data.pop('tier_conversion',None); context.user_data.pop('tier_pending_upload',None)
        await q.answer('Cancelado. As cartas cadastradas foram mantidas.')
        await _show(q,'Operação encerrada. Nenhuma conversão foi aplicada.',[[InlineKeyboardButton('Studio',callback_data='studio_menu')]])
        return
    if action in ('open','enable','inherit','unit'):
        conn=get_db();cur=conn.cursor();scope=_scope(cur,p[2],int(p[3]))
        if not scope:
            cur.close();conn.close();await q.answer('Conjunto indisponível ou carta de evento.',show_alert=True);return
        current=effective(cur,scope['cat'],scope['sub'],scope['ss'],scope['name'])
        if action=='open':
            cur.close();conn.close();await q.answer()
            suffix=f"{scope['kind']}|{scope['id']}"
            await _show(q,f"💎 <b>Tiers · {esc(scope['label'])}</b>\n\nRegra atual: <b>{'tiers liberados' if current else 'unitário'}</b>.\nA regra mais específica prevalece: categoria → subcategoria → sub-subcategoria → nome. Exceções de um nome valem só nesse caminho.",[[InlineKeyboardButton('Permitir vários tiers',callback_data=f'tiercfg|enable|{suffix}')],[InlineKeyboardButton('Permitir só uma carta',callback_data=f'tiercfg|unit|{suffix}')],[InlineKeyboardButton('Usar regra do nível anterior',callback_data=f'tiercfg|inherit|{suffix}')],[InlineKeyboardButton('Studio',callback_data='studio_menu')]])
            return
        inherited=effective(cur,scope['cat'],scope['sub'],scope['ss'],scope['name'],skip=scope['key'])
        mode = None if action=='inherit' else action=='enable'
        if mode is True or (mode is None and inherited):
            if mode is None: cur.execute('DELETE FROM regras_tiers WHERE chave=%s',(scope['key'],))
            else: cur.execute('INSERT INTO regras_tiers VALUES(%s,TRUE) ON CONFLICT(chave) DO UPDATE SET usa_tiers=TRUE',(scope['key'],))
            conn.commit();cur.close();conn.close();await q.answer('Regra atualizada. Nenhuma carta foi apagada.')
            await _show(q,'✅ Tiers liberados neste nível. Exceções mais específicas continuam valendo.',[[InlineKeyboardButton('Revisar regra',callback_data=f"tiercfg|open|{scope['kind']}|{scope['id']}")]])
            return
        cur.close();conn.close()
        context.user_data['tier_conversion']=dict(scope=scope,inherit=mode is None,session=secrets.token_hex(6),chat_id=update.effective_chat.id)
        await q.answer()
        if scope['kind']=='name':
            await _preview(q,context)
        else:
            token=context.user_data['tier_conversion']['session']
            await _show(q,f"📂 <b>{esc(scope['label'])}</b>\n\nAplicar o modo unitário também aos nomes já cadastrados?\n\n<b>Sim:</b> manter Tier 1 e excluir Tier 2 a SS+, após resolver pendências e confirmar novamente.\n<b>Não:</b> preservar as regras atuais dos nomes existentes e usar unitário para novos nomes que seguirem este nível.",[[InlineKeyboardButton('Sim, padronizar existentes',callback_data=f'tiercfg|existing|{token}')],[InlineKeyboardButton('Não, só os próximos nomes',callback_data=f'tiercfg|future|{token}')],[InlineKeyboardButton('Cancelar',callback_data=f'tiercfg|cancel|{token}')]])
        return
    state=context.user_data.get('tier_conversion')
    if not state:
        await q.answer('Sessão expirada. Abra a configuração de tiers novamente.',show_alert=True);return
    if action=='existing':
        await q.answer();await _preview(q,context);return
    if action=='pending':
        await q.answer();await _ask_pending(q,context);return
    if action not in ('future','confirm'):
        await q.answer();return
    if action=='confirm' and (len(p)<3 or p[2]!=state.get('token') or state.get('expires',0)<time.time()):
        await q.answer('Confirmação expirada. Revise novamente.',show_alert=True);return
    conn=get_db();cur=conn.cursor()
    try:
        cur.execute('LOCK TABLE cartas IN SHARE ROW EXCLUSIVE MODE')
        cur.execute('LOCK TABLE regras_tiers IN SHARE ROW EXCLUSIVE MODE')
        rows=_cards(cur,state['scope']);groups=_groups(rows)
        if action=='confirm' and (rows!=state.get('rows') or any(not g['has_t1'] for g in groups)):
            conn.rollback();await q.answer('O conjunto mudou. Revise novamente.',show_alert=True)
            cur.close();conn.close();await _preview(q,context);return
        # Preservar explicitamente os nomes antigos quando o admin escolhe só os futuros.
        for g in groups:
            if action=='future':
                mode=effective(cur,g['cat'],g['sub'],g['ss'],g['name'])
                cur.execute('INSERT INTO regras_tiers VALUES(%s,%s) ON CONFLICT(chave) DO UPDATE SET usa_tiers=EXCLUDED.usa_tiers',(g['key'],mode))
            else:
                cur.execute('DELETE FROM regras_tiers WHERE chave=%s',(g['key'],))
        scope=state['scope']
        if action=='confirm' and scope['kind']=='cat':
            cur.execute("DELETE FROM regras_tiers WHERE chave IN (SELECT 'sub:'||id FROM subcategorias WHERE categoria_id=%s)",(scope['cat'],))
            cur.execute("DELETE FROM regras_tiers WHERE chave IN (SELECT 'ss:'||ss.id FROM subsubcategorias ss JOIN subcategorias s ON s.id=ss.subcategoria_id WHERE s.categoria_id=%s)",(scope['cat'],))
        elif action=='confirm' and scope['kind']=='sub':
            cur.execute("DELETE FROM regras_tiers WHERE chave IN (SELECT 'ss:'||id FROM subsubcategorias WHERE subcategoria_id=%s)",(scope['sub'],))
        if state['inherit']: cur.execute('DELETE FROM regras_tiers WHERE chave=%s',(scope['key'],))
        else: cur.execute('INSERT INTO regras_tiers VALUES(%s,FALSE) ON CONFLICT(chave) DO UPDATE SET usa_tiers=FALSE',(scope['key'],))
        if action=='confirm':
            ids=[r[0] for r in rows if r[2]!=1]
            cur.execute("UPDATE trocas SET status='cancelada' WHERE status='pendente' AND (carta_oferecida_id=ANY(%s) OR carta_pedida_id=ANY(%s))",(ids,ids))
            cur.execute('DELETE FROM cartas WHERE id=ANY(%s)',(ids,))
        conn.commit()
    except Exception:
        conn.rollback();cur.close();conn.close();raise
    cur.close();conn.close()
    context.user_data.pop('tier_conversion',None);context.user_data.pop('tier_pending_upload',None)
    await q.answer('Configuração aplicada.')
    await _show(q,'✅ Modo unitário aplicado.' + (' Os nomes existentes foram preservados.' if action=='future' else ' Foram mantidas as cartas Tier 1.'),[[InlineKeyboardButton('Studio',callback_data='studio_menu')]])


async def handler_tier_pending_media(update, context):
    g=context.user_data.get('tier_pending_upload')
    if not g: return
    if context.user_data.get('tier_pending_chat')!=update.effective_chat.id:return
    if not tem_permissao(update.effective_user.id,'cartas'):
        context.user_data.pop('tier_pending_upload',None);return
    msg=update.effective_message
    if not (msg.photo or msg.animation or (msg.document and (msg.document.mime_type or '').startswith('image/'))): return
    from handlers import card_studio
    d=dict(admin_id=update.effective_user.id,cat_id=g['cat'],cat_nome=g['cat_name'],sub_id=g['sub'],sub_nome=g['sub_name'],subsub_id=g['ss'],subsub_nome=g['ss_name'],nome_carta=g['name'],event_id=None,cadastro_modo='manual',pending_create=True,force_tier1_pending=True)
    d['raw_file_id']=msg.photo[-1].file_id if msg.photo else (msg.animation.file_id if msg.animation else msg.document.file_id)
    d['media_type']='animation' if msg.animation else 'photo'
    if '#' in (msg.caption or ''):
        from handlers.tag_rules import parse_tags
        try:
            d['quick_tags']=parse_tags(msg.caption)
        except ValueError as exc:
            await msg.reply_text(str(exc));raise ApplicationHandlerStop
    conn=get_db();cur=conn.cursor()
    cur.execute('SELECT 1 FROM cartas WHERE categoria_id=%s AND subcategoria_id IS NOT DISTINCT FROM %s AND subsubcategoria_id IS NOT DISTINCT FROM %s AND LOWER(TRIM(nome))=LOWER(TRIM(%s)) AND event_id IS NULL AND tier=1',(g['cat'],g['sub'],g['ss'],g['name']))
    exists=cur.fetchone();cur.close();conn.close()
    if not exists:
        await card_studio._salvar_nova_carta(update,SimpleNamespace(user_data=d,bot=context.bot),1)
    await _ask_pending(msg,context)
    raise ApplicationHandlerStop
