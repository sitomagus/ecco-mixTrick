import asyncio,io,json,csv,re
from html import escape
from datetime import datetime,timedelta,timezone
from telegram import InlineKeyboardButton as B,InlineKeyboardMarkup as K
from .beta_common import S,tx,catalog,admin
from .beta_rules import VERSION,SS_CHANCE,WEIGHTS

def tier_icon(tier):
    from .emoji_rules import BASIC_TIERS
    icon=S['obter_emoji_tier'](tier)
    match=re.search(r'emoji-id=["\'](\d+)["\']',icon)
    basic=BASIC_TIERS[tier]
    return f'<tg-emoji emoji-id="{match[1]}">{basic}</tg-emoji>' if match else basic

def format_check(text,html=True):
    from .emoji_rules import BASIC_TIERS
    text=escape(text) if html else text
    return re.sub(r'\[\[tier:([1-6])\]\]',lambda m:tier_icon(int(m[1])) if html else BASIC_TIERS[int(m[1])],text)

def norm(s):return s.casefold().replace('æ','ae').strip().lstrip('#')

def argument_text(update,ctx):
    text=update.effective_message.text or ''
    if text.startswith('/'):
        parts=text.split(None,1)
        return parts[1] if len(parts)>1 else ''
    return ' '.join(ctx.args)


def check(text):
    scope,*names=text.split('|',1);tokens=scope.split();tags=[norm(t) for t in tokens if t.startswith('#')]
    scope=' '.join(t for t in tokens if not t.startswith('#')).strip()
    with tx() as cur:cards=catalog(cur)
    cards=[c for c in cards if (not scope or any(norm(x or '')==norm(scope) for x in (c['category'],c['sub'],c['group']))) and (not tags or all(t in [norm(x) for x in c['tags']] for t in tags))]
    groups={}
    for c in cards:
        key=(c['cat_id'],c['sub_id'],c['ss_id'],c['event_id'],norm(c['name']))
        groups.setdefault(key,[]).append(c)
    out=[];existing=set()
    for key,values in groups.items():
        c=values[0];existing.add(norm(c['name']));found={v['tier'] for v in values};expected=set(range(1,7)) if c['usa_tiers'] and not c['event_id'] else {1}
        missing=expected-found if c['usa_tiers'] else (set() if values else {1})
        tagtext=', '.join('#'+t for t in sorted({t for v in values for t in v['tags']})) or 'sem tags'
        foundtext=' '.join(f"[[tier:{v['tier']}]] T{v['tier']} #{v['id']}" for v in values)
        out.append(f"{c['name']} · {' / '.join(x for x in (c['category'],c['sub'],c['group']) if x)}\n{tagtext}\n{foundtext}\n"+('Falta: '+', '.join('SS+' if t==6 else f'T{t}' for t in sorted(missing)) if missing else 'Completo'))
    if names:
        requested=[x.strip() for x in re.split(r'[,;\n]+',names[0]) if x.strip()]
        wanted={norm(x) for x in requested};out=[line for line in out if norm(line.split(' · ')[0]) in wanted]
        out+=['Não cadastrado: '+x for x in requested if norm(x) not in existing]
    return sorted(out,key=lambda x:(norm(x.splitlines()[1]) if len(x.splitlines())>1 else '',norm(x)))

async def command(update,ctx):
    uid=update.effective_user.id
    if not admin(uid,'cartas'):return
    text=argument_text(update,ctx)
    if not text:raise ValueError('Use /conferir Genshin #Liyue | Zhongli, Xiao, Hu Tao\nSem a lista, mostra toda a coleção; #tag é opcional. Também aceita várias linhas.')
    results=await asyncio.to_thread(check,text);ctx.user_data['studio_check']=results
    await page(update.effective_message,results,0)

async def page(msg,results,n):
    n=max(0,min(n,max(0,(len(results)-1)//4)))
    # Corpo detalhado também é exportável, sem truncar coleções grandes.
    text='🧭 <b>Conferência do catálogo</b>\n\n'+format_check('\n\n'.join(results[n*4:n*4+4]) or 'Nenhum nome encontrado.')+f'\n\nPágina {n+1}/{max(1,(len(results)+3)//4)}'
    keys=[]
    if n:keys.append(B('⬅️',callback_data=f'check|{n-1}'))
    if (n+1)*4<len(results):keys.append(B('➡️',callback_data=f'check|{n+1}'))
    markup=K(([keys] if keys else [])+[[B('📄 Exportar lista',callback_data='check|export')]])
    if getattr(msg,'from_user',None) and msg.from_user.is_bot:await msg.edit_text(text,parse_mode='HTML',reply_markup=markup)
    else:await msg.reply_text(text,parse_mode='HTML',reply_markup=markup)

async def callback(update,ctx):
    if not admin(update.effective_user.id,'cartas'):return
    q=update.callback_query;await q.answer();r=ctx.user_data.get('studio_check')
    if r is None:raise ValueError('Abra /conferir novamente.')
    if q.data.endswith('export'):await q.message.reply_document(io.BytesIO(format_check('\n\n'.join(r),html=False).encode()),filename='conferencia-catalogo.txt')
    else:await page(q.message,r,int(q.data.split('|')[1]))

async def release_names(update,ctx):
    if not admin(update.effective_user.id,'cartas'):return
    names=[x.strip() for x in re.split(r'[,;\n]+',argument_text(update,ctx)) if x.strip()]
    if not names:raise ValueError('Use /liberar Nome, Outro Nome. Você revisará todos os caminhos encontrados.')
    with tx() as cur:cards=catalog(cur)
    wanted={norm(x) for x in names};groups={}
    for c in cards:
        if norm(c['name']) in wanted:groups[(c['cat_id'],c['sub_id'],c['ss_id'],c['event_id'],c['name'])]=c
    if not groups:raise ValueError('Nenhum nome encontrado.')
    import secrets
    token=secrets.token_hex(4);ctx.user_data['release_names']=(token,list(groups))
    lines=[' / '.join(x for x in (c['category'],c['sub'],c['group'],c['name']) if x) for c in groups.values()]
    await update.effective_message.reply_document(io.BytesIO('\n'.join(lines).encode()),filename='nomes-para-liberar.txt',caption=f'Liberar {len(lines)} conjuntos nos caminhos listados?',reply_markup=K([[B('✅ Liberar nomes',callback_data='releasenames|'+token)]]))

async def release_callback(update,ctx):
    if not admin(update.effective_user.id,'cartas'):return
    q=update.callback_query;pending=ctx.user_data.pop('release_names',None)
    if not pending or pending[0]!=q.data.split('|')[1]:raise ValueError('Confirmação expirada.')
    # Helper oficial usa sua própria conexão; aqui usamos a mesma chave e uma transação para o lote.
    from .card_studio import _chave_conjunto_giro
    with tx() as cur:
        for cat,sub,ss,event_id,name in pending[1]:
            cur.execute('''INSERT INTO liberacoes_giro(chave,categoria_id,subcategoria_id,subsubcategoria_id,event_id,nome,liberado_por,disponivel)
            VALUES(%s,%s,%s,%s,%s,%s,%s,TRUE) ON CONFLICT(chave) DO UPDATE SET disponivel=TRUE,liberado_por=EXCLUDED.liberado_por''',(_chave_conjunto_giro(cat,sub,ss,event_id,name),cat,sub,ss,event_id,name,q.from_user.id))
    await q.answer('Nomes liberados.');await q.edit_message_reply_markup(reply_markup=None)

async def report(update,ctx):
    if not admin(update.effective_user.id):return
    args=ctx.args
    if args and args[0] in ('teste','normal'):
        if update.effective_user.id not in S['SUPER_ADMINS']:return
        uid=int(args[1])
        with tx() as cur:
            if args[0]=='teste':cur.execute('INSERT INTO beta_test_accounts VALUES(%s) ON CONFLICT DO NOTHING',(uid,))
            else:cur.execute('DELETE FROM beta_test_accounts WHERE user_id=%s',(uid,))
        await update.effective_message.reply_text('Classificação da conta atualizada.');return
    days=int(args[0]) if args else 7
    if not 1<=days<=90:raise ValueError('Escolha de 1 a 90 dias: /beta 7.')
    since=datetime.now(timezone.utc)-timedelta(days=days)
    with tx() as cur:
        cur.execute('''SELECT e.at,e.version,e.user_id,e.kind,e.details FROM beta_events e
        WHERE e.at>=%s AND NOT EXISTS(SELECT 1 FROM beta_test_accounts t WHERE t.user_id=e.user_id)
        ORDER BY e.id LIMIT 100001''',(since,));rows=cur.fetchall()
        if len(rows)>100000:raise ValueError('Período grande demais. Exporte menos dias para não omitir registros.')
        cur.execute('''SELECT COUNT(*),COALESCE(SUM(aqua_coins),0),COALESCE(SUM(giros_restantes),0) FROM usuarios u
        WHERE NOT EXISTS(SELECT 1 FROM beta_test_accounts t WHERE t.user_id=u.user_id)''');snapshot=cur.fetchone()
        cur.execute('SELECT id,tier FROM cartas');tiers=dict(cur.fetchall())
    from collections import Counter
    from .beta_common import decode
    totals=Counter();drops=Counter();first_interest={};waits=[]
    for at,version,uid,kind,details in rows:
        details=decode(details)
        if kind in ('daily_mixes','initial_mixes','vitrine_bonus'):totals['mixes_received']+=details.get('quantity',0)
        if kind=='mix_purchase':totals['mixes_purchased']+=details.get('quantity',0)
        if kind=='admin_mixes':totals['admin_mixes_adjustment']+=details.get('quantity',0)
        if kind=='mix_spent':totals['mixes_spent']+=details.get('quantity',0)
        coins=details.get('coins',0)
        totals['coins_received' if coins>=0 else 'coins_spent']+=abs(coins)
        if kind=='wishlist_interest':first_interest.setdefault((uid,details['card']),at)
        if kind=='drop':
            drops['event' if details.get('event') else str(details.get('tier',tiers.get(details['card'],'removed')))]+=details['quantity']
            key=(uid,details['card'])
            if key in first_interest:waits.append((at-first_interest.pop(key)).total_seconds()/86400)
        if kind=='weekly_buy':
            totals['weekly_copies_bought']+=1
            totals['weekly_cards_consumed']+=sum((details.get('cards') or {}).values())
    counts=Counter(r[3] for r in rows);active=len({r[2] for r in rows if r[2]})
    summary={'version':VERSION,'since':since.isoformat(),'events':dict(counts),'active_accounts':active,'accounts_now':snapshot[0],'coins_now':snapshot[1],'mixes_now':snapshot[2],
             'limits':'Registros começam nesta atualização. Inventário antigo não prova origem; interesse só é medido a partir do registro. Contas de teste excluídas.',
             'drop_rules_internal':{'ss':SS_CHANCE,'common_weights':WEIGHTS},
             'totals':dict(totals),'drops_by_tier':dict(drops),
             'mixes_spent_per_active_account':round(totals['mixes_spent']/active,2) if active else 0,
             'wishlist_to_mix_drop_days':{'observations':len(waits),'average':round(sum(waits)/len(waits),2) if waits else None,
             'limit':'Somente interesses e drops observados neste período; não representa toda obtenção por troca/loja.'}}
    import zipfile
    from .beta_diagnostics import collect,write_archive
    diagnostic=await asyncio.to_thread(collect,since)
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        write_archive(z,diagnostic)
        z.writestr('resumo.json',json.dumps(summary,ensure_ascii=False,indent=2))
        z.writestr('LEIA-ME.txt',f"Ecco-Mix · análise da beta\nPeríodo: {days} dias\nContas ativas: {active}\nRegras: {VERSION}\n\nTotais:\n"+'\n'.join(f'{key}: {value}' for key,value in totals.items())+'\n\n'+summary['limits'])
        z.writestr('eventos.jsonl','\n'.join(json.dumps({'at':r[0].isoformat(),'version':r[1],'account':r[2],'kind':r[3],'details':r[4]},ensure_ascii=False) for r in rows))
    await update.effective_message.reply_document(io.BytesIO(output.getvalue()),filename='analise-beta.zip',caption=f'Beta · {days} dias · {active} contas ativas. Arquivo interno: não publicar no canal.')
