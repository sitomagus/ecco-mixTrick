"""Reinício individual de conta: somente superadmins, sem apagar contribuições."""
from __future__ import annotations
import secrets as _secrets
import time as _time
import logging as _logging


def bind_namespace(namespace):
    globals().update({k: v for k, v in namespace.items() if not k.startswith("__")})


__all__ = ["callback_conta_reset", "handler_conta_reset_busca"]
_BACK = [[("🔙 Voltar ao Studio", "studio_menu")]]


def _markup(rows):
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data=data) for label, data in row] for row in rows])


async def _show(target, text, rows=None):
    await target.reply_text(text, parse_mode="HTML", reply_markup=_markup(rows or _BACK))


def _read_account(user_id):
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT u.user_id,u.apelido,u.username,u.aqua_coins,u.giros_restantes,
            COALESCE((SELECT SUM(quantidade) FROM inventario WHERE user_id=u.user_id),0),
            EXISTS(SELECT 1 FROM admins WHERE user_id=u.user_id)
            FROM usuarios u WHERE u.user_id=%s""", (user_id,))
        return cur.fetchone()
    finally:
        cur.close(); conn.close()


async def _preview(target, context, user_id):
    row = _read_account(user_id)
    context.user_data.pop("conta_reset_pending", None)
    if not row:
        await _show(target, "Não encontrei essa conta. Abra a busca novamente.")
        return
    uid, alias, username, coins, mixes, copies, staff = row
    if staff or uid in SUPER_ADMINS:
        await _show(target, "🛡️ <b>Conta protegida</b>\n\nEssa pessoa tem cargo na equipe e não pode ser excluída. Retire todos os cargos antes de tentar novamente.")
        return
    token = _secrets.token_hex(8)
    context.user_data["conta_reset_pending"] = {"uid": uid, "token": token, "expires": _time.time()+600}
    text = (f"🧹 <b>Excluir esta conta?</b>\n\n"
            f"👤 {esc(alias or 'Sem apelido')} · <code>{uid}</code>\n"
            f"{esc('@'+username) if username else 'Sem @ cadastrado'}\n"
            f"♻️ {copies} cópias · {coins or 0} EccoCoins · {mixes or 0} mixes\n\n"
            "<blockquote>Apaga o cadastro e todos os dados pessoais e de jogo: inventário, saldo, mixes, XP, perfil, wishlist, curtidas, marcos, casamento, trocas e registros pessoais de eventos. O apelido fica livre.</blockquote>\n\n"
            "As cartas e outras contribuições que essa pessoa cadastrou permanecem no bot. A exclusão não pode ser desfeita pelo bot.")
    await _show(target, text, [[("🗑️ Confirmar exclusão da conta", f"conta_reset|confirm|{token}")], [("Cancelar", "conta_reset|cancel")]])


def _delete_account(user_id):
    """Revalida cargo e remove dados numa única transação. Nunca apaga catálogo."""
    conn = get_db(); cur = conn.cursor()
    try:
        # Impede que um cargo seja inserido entre a validação e o DELETE.
        cur.execute("LOCK TABLE admins IN SHARE ROW EXCLUSIVE MODE")
        cur.execute("SELECT 1 FROM admins WHERE user_id=%s", (user_id,))
        if cur.fetchone() or user_id in SUPER_ADMINS:
            conn.rollback()
            return "protected"
        cur.execute("SELECT user_id FROM usuarios WHERE user_id=%s FOR UPDATE", (user_id,))
        if not cur.fetchone():
            conn.rollback()
            return "missing"
        cur.execute("UPDATE usuarios SET casado_com=NULL WHERE casado_com=%s", (user_id,))
        for table, predicate, params in (
            ("inventario", "user_id=%s", (user_id,)),
            ("trocas", "remetente_id=%s OR destinatario_id=%s", (user_id,user_id)),
            ("evento_giros_dados", "user_id=%s", (user_id,)),
            ("evento_usuarios", "user_id=%s", (user_id,)),
            ("evento_presentes", "remetente_id=%s OR destinatario_id=%s", (user_id,user_id)),
            ("banimentos", "user_id=%s", (user_id,)),
            ("admin_ultima_midia", "user_id=%s", (user_id,)),
            ("admin_update_deliveries", "user_id=%s", (user_id,)),
            ("ecco_music_perfis", "id=%s", (user_id,)),
            ("beta_owners", "owner=%s", (user_id,)),
            ("public_drafts", "owner=%s", (user_id,)),
            ("beta_events", "user_id=%s", (user_id,)),
        ):
            # A tabela de avisos pode não existir em instalações sem notificações.
            cur.execute("SELECT to_regclass(%s)", (table,))
            if cur.fetchone()[0]:
                cur.execute(f"DELETE FROM {table} WHERE {predicate}", params)
        cur.execute("UPDATE liberacoes_giro SET liberado_por=NULL WHERE liberado_por=%s", (user_id,))
        cur.execute("UPDATE banimentos SET aplicado_por=0 WHERE aplicado_por=%s", (user_id,))
        # FKs CASCADE removem wishlist, curtidas, marcos e vínculos de casamento.
        cur.execute("DELETE FROM usuarios WHERE user_id=%s", (user_id,))
        conn.commit()
        return "deleted"
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close(); conn.close()


def _clear_account_sessions(application, user_id):
    application.drop_user_data(user_id)
    # Invalida rascunhos de trocas/presentes que ainda apontavam para a conta.
    for data in application.user_data.values():
        for key in ("tradeui", "doarui", "natal_presente", "conta_reset_pending"):
            flow = data.get(key)
            if isinstance(flow, dict) and any(flow.get(field) == user_id for field in ("sender_id", "target_id", "from", "to", "uid")):
                data.pop(key, None)
    # O estado de conversa é separado do user_data no python-telegram-bot.
    for handlers in application.handlers.values():
        for handler in handlers:
            if isinstance(handler, ConversationHandler) and handler.per_user:
                user_index = int(handler.per_chat)
                for key in list(handler._conversations):
                    if len(key) > user_index and key[user_index] == user_id:
                        handler._conversations.pop(key, None)


async def callback_conta_reset(update, context):
    q = update.callback_query
    await q.answer()
    if q.from_user.id not in SUPER_ADMINS:
        return
    parts = q.data.split("|")
    action = parts[1]
    if action == "cancel":
        context.user_data.pop("conta_reset_pending", None)
        context.user_data.pop("conta_reset_search", None)
        await q.edit_message_reply_markup(reply_markup=None)
        await _show(q.message, "🫧 Exclusão cancelada. Nenhum dado foi apagado.")
    elif action == "start":
        context.user_data.pop("conta_reset_pending", None)
        context.user_data["conta_reset_search"] = True
        await _show(q.message, "🧹 <b>Excluir conta de usuário</b>\n\nEnvie o apelido, @ ou ID da conta. Você verá uma prévia antes de confirmar.\n\nContas com cargo ativo são protegidas. Digite /cancelar para sair.", [[("Cancelar", "conta_reset|cancel")]])
    elif action == "pick" and len(parts) == 3:
        try:
            uid = int(parts[2])
        except ValueError:
            return
        context.user_data.pop("conta_reset_search", None)
        await _preview(q.message, context, uid)
    elif action == "confirm":
        pending = context.user_data.get("conta_reset_pending")
        if not pending or len(parts) != 3 or pending["token"] != parts[2] or pending["expires"] < _time.time():
            await _show(q.message, "Essa confirmação expirou. Busque a conta novamente.")
            return
        try:
            result = _delete_account(pending["uid"])
        except Exception:
            _logging.getLogger(__name__).exception("Falha ao excluir conta de teste")
            await _show(q.message, "Não foi possível concluir. A exclusão foi desfeita; tente novamente.")
            return
        context.user_data.pop("conta_reset_pending", None)
        await q.edit_message_reply_markup(reply_markup=None)
        if result == "protected":
            await _show(q.message, "🛡️ A conta agora tem cargo na equipe. Exclusão bloqueada; nenhum dado foi apagado.")
        elif result == "missing":
            await _show(q.message, "Essa conta já não existe. Nenhuma outra conta foi alterada.")
        else:
            _clear_account_sessions(context.application, pending["uid"])
            await _show(q.message, "🫧 <b>Conta excluída.</b>\n\nO apelido ficou livre e a pessoa pode começar novamente pelo /start. As contribuições dela ao catálogo e às configurações continuam no bot.")
    raise ApplicationHandlerStop


async def handler_conta_reset_busca(update, context):
    if not context.user_data.get("conta_reset_search"):
        return
    if not update.effective_user or update.effective_user.id not in SUPER_ADMINS:
        context.user_data.pop("conta_reset_search", None)
        return
    msg = update.effective_message
    if not msg or not msg.text:
        return
    text = msg.text.strip()
    if text.startswith("/"):
        context.user_data.pop("conta_reset_search", None)
        if text.split()[0].split("@")[0].lower() in ("/cancel", "/cancelar"):
            await _show(msg, "🫧 Busca cancelada. Nenhum dado foi apagado.")
            raise ApplicationHandlerStop
        return
    term = text.lstrip("@")
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT user_id,apelido,username FROM usuarios
            WHERE user_id::text=%s OR LOWER(apelido)=LOWER(%s) OR LOWER(username)=LOWER(%s)
            ORDER BY user_id LIMIT 11""", (term,term,term))
        rows = cur.fetchall()
    finally:
        cur.close(); conn.close()
    if not rows:
        await _show(msg, "Não encontrei essa conta. Envie o apelido completo, @ ou ID. Use /cancelar para sair.", [[("Cancelar", "conta_reset|cancel")]])
    elif len(rows) == 1:
        context.user_data.pop("conta_reset_search", None)
        await _preview(msg, context, rows[0][0])
    else:
        await _show(msg, "Escolha a conta para revisar:", [[(f"{alias or username or 'Sem apelido'} · {uid}", f"conta_reset|pick|{uid}")] for uid,alias,username in rows[:10]] + [[("Cancelar", "conta_reset|cancel")]])
    raise ApplicationHandlerStop
