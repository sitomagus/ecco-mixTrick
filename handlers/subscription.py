"""Verificação de entrada no canal oficial antes de usar o bot."""
from __future__ import annotations

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationHandlerStop, ContextTypes


REQUIRED_CHANNEL = "@eccomixclub"
REQUIRED_CHANNEL_URL = "https://t.me/eccomixclub"


def bind_namespace(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})


__all__ = ["handler_acesso_canal"]


def _teclado_entrada() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📣 Entrar no canal", url=REQUIRED_CHANNEL_URL)],
        [InlineKeyboardButton("✅ Já entrei · verificar", callback_data="canal_obrigatorio|verificar")],
    ])


async def _membro_do_canal(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    membro = await context.bot.get_chat_member(REQUIRED_CHANNEL, user_id)
    if membro.status in ("creator", "administrator", "member"):
        return True
    return membro.status == "restricted" and bool(getattr(membro, "is_member", False))


async def handler_acesso_canal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Aplica o bloqueio de entrada antes dos comandos, conversas e botões."""
    await handler_usuario_banido(update, context)

    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return

    # Editores e administradores precisam continuar conseguindo operar o Studio.
    if eh_editor(user.id):
        return

    query = update.callback_query
    verificando = bool(query and query.data == "canal_obrigatorio|verificar")

    # Em grupos, não consulta a inscrição a cada mensagem comum; comandos e
    # botões do bot continuam sujeitos à verificação.
    if chat.type != "private" and not query:
        message = update.effective_message
        if not message or not message.text or not message.text.lstrip().startswith("/"):
            return

    try:
        inscrito = await _membro_do_canal(context, user.id)
    except Exception:
        if query:
            await query.answer(
                "Não consegui verificar agora. Tente novamente; se continuar, avise a equipe do bot.",
                show_alert=True,
            )
        elif update.effective_message:
            await update.effective_message.reply_text(
                "⚠️ Não consegui confirmar sua inscrição no canal agora. Tente novamente em instantes."
            )
        raise ApplicationHandlerStop

    if inscrito:
        if verificando:
            await query.answer("Inscrição confirmada!")
            try:
                await query.edit_message_text("✅ Inscrição confirmada! Seu Ecco-Mix Trick está pronto:")
            except Exception:
                pass
            await cmd_start(update, context)
            raise ApplicationHandlerStop

        if query and query.data.startswith("apelido_registro|"):
            return

        if chat.type == "private":
            estado_cadastro = context.user_data.get("cadastro_apelido_estado")
            message = update.effective_message
            if estado_cadastro == "digitando" and not query and message and message.text and not message.text.startswith("/"):
                return
            if estado_cadastro == "confirmando" and not query and message and message.text and not message.text.startswith("/"):
                await message.reply_text("Use os botões da mensagem anterior para confirmar ou escolher outro apelido.")
                raise ApplicationHandlerStop

            _, tem_apelido = obter_apelido(user.id, user.username)
            if not tem_apelido:
                comando = ""
                if message and message.text and message.text.startswith("/"):
                    comando = message.text.split(maxsplit=1)[0].split("@", 1)[0].lower()
                if comando in ("/start", "/ajuda", "/apelido"):
                    return
                if query:
                    await query.answer("Conclua primeiro o cadastro do seu apelido.", show_alert=True)
                    if estado_cadastro not in ("digitando", "confirmando"):
                        await _solicitar_apelido(message, context)
                else:
                    await _solicitar_apelido(message, context)
                raise ApplicationHandlerStop
            return

        # Em grupos, encaminha novos jogadores ao privado para concluir o nome.
        _, tem_apelido = obter_apelido(user.id, user.username)
        if not tem_apelido:
            if query:
                await query.answer("Abra o privado do bot e envie /start para cadastrar seu apelido.", show_alert=True)
            elif update.effective_message:
                await update.effective_message.reply_text(
                    "Abra o privado do Ecco-Mix Trick e envie /start para cadastrar seu apelido permanente."
                )
            raise ApplicationHandlerStop
        return

    if verificando:
        await query.answer("Ainda não aparece sua inscrição. Entre no canal e tente de novo.", show_alert=True)
        raise ApplicationHandlerStop

    texto = obter_texto_publico("canal_obrigatorio_prompt")
    if query:
        await query.answer("Entre no canal oficial para continuar.", show_alert=True)
        await context.bot.send_message(
            chat_id=chat.id,
            text=texto,
            reply_markup=_teclado_entrada(),
            parse_mode="HTML",
        )
    elif update.effective_message:
        await update.effective_message.reply_text(
            texto,
            reply_markup=_teclado_entrada(),
            parse_mode="HTML",
        )
    raise ApplicationHandlerStop
