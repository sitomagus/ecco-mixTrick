"""Registro dos novos fluxos sem ampliar o arquivo de entrada."""
import asyncio,functools,logging
from datetime import datetime,timedelta,timezone
from telegram.ext import CommandHandler,CallbackQueryHandler,MessageHandler,filters,ApplicationHandlerStop
from .beta_common import S,configure as configure_common,tx
from . import weekly,beta_market,studio_check,public_updates

def safe(handler):
    @functools.wraps(handler)
    async def run(update,ctx):
        try:
            await handler(update,ctx)
            if not update.callback_query:await public_updates.notice_next(update,ctx)
        except ApplicationHandlerStop:raise
        except (ValueError,KeyError,IndexError) as error:
            if not update.callback_query and isinstance(error,ValueError) and 'negociação ativa' in str(error):
                from .transfer_safety import suspicious
                await suspicious(update,ctx,str(error))
            if update.callback_query and isinstance(error,ValueError):
                from .transfer_safety import suspicious
                if (update.callback_query.data or '').startswith(('btrade|','sint|confirm','weekly')):
                    await suspicious(update,ctx,str(error)[:160])
            text=str(error) if isinstance(error,ValueError) else 'Confira os argumentos. Use /admininfo ou /comandos para ver os exemplos.'
            await update.effective_message.reply_text(text)
        except Exception:
            logging.exception('Falha em fluxo beta')
            await update.effective_message.reply_text('Não consegui concluir. Nenhuma operação incompleta será confirmada; confira o painel e tente novamente.')
        raise ApplicationHandlerStop
    return run

async def trade(update,ctx):
    if not await beta_market.trade(update,ctx):await S['cmd_trocar'](update,ctx)

async def vip(update,ctx):
    if update.effective_user.id not in S['SUPER_ADMINS']:return
    uid,days=map(int,ctx.args)
    if not 1<=days<=31:raise ValueError('Use /vipbeta ID dias (1 a 31). Não cobra pagamentos.')
    now=datetime.now(timezone.utc)
    with tx() as cur:
        cur.execute('''INSERT INTO beta_vip(user_id,expires,cycle,rerolls) VALUES(%s,%s,%s,3)
        ON CONFLICT(user_id) DO UPDATE SET expires=EXCLUDED.expires,
        cycle=CASE WHEN beta_vip.expires<now() THEN EXCLUDED.cycle ELSE beta_vip.cycle END,
        rerolls=CASE WHEN beta_vip.expires<now() THEN 3 ELSE beta_vip.rerolls END''',(uid,now+timedelta(days=days),now.isoformat()))
    await update.effective_message.reply_text('VIP de teste ativado. Três rerolls no ciclo; reativar dentro do mesmo ciclo não repõe rerolls.')

async def create_auto(update,ctx):
    """/criar com mídia passa ao cadastro sequencial existente, sem duplicar o editor."""
    from . import card_studio as studio
    await studio.cmd_criar_carta(update,ctx)

async def tools_menu(update,ctx):
    if not S['eh_editor'](update.effective_user.id):return
    q=update.callback_query;await q.answer();action=q.data.split('|')[1]
    if action=='check':
        if not S['tem_permissao'](q.from_user.id,'cartas'):return
        ctx.user_data['studio_check_input']=True
        await q.message.reply_text('Envie a coleção e, se desejar, #tag e nomes.\nEx.: Genshin #Liyue | Zhongli, Xiao, Hu Tao\n/cancelar para sair.')
    elif action=='report':
        ctx.args=['7'];await studio_check.report(update,ctx)
    elif action=='news':await public_updates.command(update,ctx)

async def auxiliary_text(update,ctx):
    text=update.effective_message.text or ''
    if text.split('@')[0] in ('/cancel','/cancelar') and (ctx.user_data.get('quick_auto') or ctx.user_data.get('studio_check_input')):
        for key in ('quick_auto','cadastro_modo','tier_escolhido','quick_tag_spec','studio_check_input'):ctx.user_data.pop(key,None)
        await update.effective_message.reply_text('Fluxo encerrado. Cartas já cadastradas foram mantidas.')
        raise ApplicationHandlerStop
    if ctx.user_data.get('studio_check_input') and not text.startswith('/'):
        ctx.user_data.pop('studio_check_input',None);ctx.args=[text];await safe(studio_check.command)(update,ctx)

def register(app,namespace):
    from .beta_diagnostics import observe_command
    app.add_handler(MessageHandler(filters.COMMAND,observe_command),group=-301)
    from .negotiations import command as cancel_negotiation
    from .security_log import observe,report
    app.add_handler(CallbackQueryHandler(observe),group=-300)
    configure_common(namespace)
    commands={'cancelarnegociacao':cancel_negotiation,'seguranca':report,'semanal':weekly.command,'lojasemanal':weekly.command,'trocar':trade,
      'sintoniza':beta_market.market,'oferecer':beta_market.market,'minhasofertas':beta_market.market,
      'conferir':studio_check.command,'liberar':studio_check.release_names,'beta':studio_check.report,'publicar':public_updates.command,
      'novidades':public_updates.public_command,'vipbeta':vip}
    for command,fn in commands.items():app.add_handler(CommandHandler(command,safe(fn)))
    for pattern,fn in [(r'^sint\|',beta_market.sintoniza_callback),(r'^weekly',weekly.callback),(r'^btrade\|',beta_market.callback_trade),
      (r'^betastudio\|',tools_menu),(r'^newsreview\|',public_updates.command),
      (r'^check\|',studio_check.callback),(r'^releasenames\|',studio_check.release_callback),(r'^news(?:edit|post)\|',public_updates.callback)]:
        app.add_handler(CallbackQueryHandler(safe(fn),pattern=pattern))
    app.add_handler(MessageHandler(filters.TEXT,public_updates.edit_text),group=-6)
    app.add_handler(MessageHandler(filters.TEXT,auxiliary_text),group=-7)
    app.add_handler(MessageHandler(filters.TEXT,beta_market.sintoniza_text),group=-8)
    app.add_handler(MessageHandler(filters.COMMAND,public_updates.notice_next),group=10)
