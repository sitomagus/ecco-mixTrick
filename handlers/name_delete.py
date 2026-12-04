"""Exclusão de todas as versões de um nome, com prévia e confirmação."""
from handlers.editor_media import leave_panel as _leave_panel
import secrets
import time


def bind_namespace(namespace):
    globals().update({k: v for k, v in namespace.items() if not k.startswith("__")})


__all__ = ["cmd_delnome", "callback_delnome"]


async def _send(target, text, buttons):
    markup = InlineKeyboardMarkup(buttons)
    if hasattr(target, "edit_message_text"):
        await _leave_panel(target,text,parse_mode="HTML",reply_markup=markup)
    else:
        await target.reply_text(text, parse_mode="HTML", reply_markup=markup)


async def _list_names(target, page=0):
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("SELECT MIN(id), MIN(nome), COUNT(*) FROM cartas GROUP BY LOWER(TRIM(nome)) ORDER BY LOWER(MIN(nome))")
        rows = cur.fetchall()
    finally:
        cur.close(); conn.close()
    pages = max(1, (len(rows) + 9) // 10)
    page = max(0, min(page, pages - 1))
    buttons = [[InlineKeyboardButton(f"{name[:38]} · {count} cartas", callback_data=f"delnome|pick|{cid}")]
               for cid, name, count in rows[page * 10:(page + 1) * 10]]
    nav = []
    if page:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"delnome|page|{page-1}"))
    nav.append(InlineKeyboardButton(f"{page+1}/{pages}", callback_data="delnome|noop"))
    if page + 1 < pages:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"delnome|page|{page+1}"))
    buttons.extend([nav, [InlineKeyboardButton("🔙 Studio", callback_data="studio_menu")]])
    await _send(target, "🗑️ <b>Excluir nome e todas as cartas</b>\n\nEscolha o nome para revisar a exclusão. Para buscar direto, use <code>/delnome nome completo</code>.\nInclui todos os tiers, categorias e versões de evento desse nome.", buttons)


async def _preview(target, context, name):
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("""SELECT c.id,c.nome,c.tier,cat.nome,e.nome FROM cartas c
            JOIN categorias cat ON cat.id=c.categoria_id
            LEFT JOIN eventos e ON e.id=c.event_id
            WHERE LOWER(TRIM(c.nome))=LOWER(TRIM(%s)) ORDER BY c.id""", (name,))
        rows = cur.fetchall()
        ids = [r[0] for r in rows]
        cur.execute("SELECT COALESCE(SUM(quantidade),0),COUNT(DISTINCT user_id) FROM inventario WHERE carta_id=ANY(%s)", (ids,))
        copies, players = cur.fetchone()
    finally:
        cur.close(); conn.close()
    if not rows:
        await _send(target, "Nome não encontrado. Use /delnome com o nome completo.", [[InlineKeyboardButton("Ver nomes", callback_data="delnome|page|0")]])
        return
    token = secrets.token_hex(8)
    context.user_data["delnome_pending"] = {"token": token, "name": rows[0][1], "ids": ids, "expires": time.time() + 600}
    lines = [f"🗑️ <b>Excluir {esc(rows[0][1])}?</b>",
             f"\n<b>{len(ids)} cartas</b> · <b>{copies}</b> cópias em <b>{players}</b> inventários.\n"]
    for cid, _, tier, cat, event in rows[:15]:
        version = event or TIERS_CONFIG[tier]["curto"]
        lines.append(f"• #{cid} · {esc(version)} · {esc(cat)}")
    if len(ids) > 15:
        lines.append(f"… e mais {len(ids)-15} versões.")
    lines.append("\n⚠️ Apaga todas as versões desse nome, inclusive de eventos, as cópias nos inventários, curtidas, wishlist, marcos da Vitrine e tags padrão. Propostas de troca pendentes serão canceladas. As categorias e tags compartilhadas permanecem. Esta exclusão não pode ser desfeita pelo bot.")
    await _send(target, "\n".join(lines), [[InlineKeyboardButton("🗑️ Confirmar exclusão completa", callback_data=f"delnome|confirm|{token}")], [InlineKeyboardButton("Cancelar", callback_data="delnome|cancel")]])


async def cmd_delnome(update, context):
    if not tem_permissao(update.effective_user.id, "cartas"):
        await update.effective_message.reply_text("Você não tem permissão para excluir cartas.")
        return
    context.user_data.pop("delnome_pending", None)
    name = " ".join(context.args or []).strip()
    if name:
        await _preview(update.effective_message, context, name)
    else:
        await _list_names(update.effective_message)


async def callback_delnome(update, context):
    q = update.callback_query
    if not tem_permissao(q.from_user.id, "cartas"):
        await q.answer("Você não tem permissão para excluir cartas.", show_alert=True)
        return
    parts = q.data.split("|")
    action = parts[1]
    if action == "noop":
        await q.answer(); return
    if action == "page":
        await q.answer(); await _list_names(q, int(parts[2])); return
    if action == "pick":
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT nome FROM cartas WHERE id=%s", (int(parts[2]),))
        row = cur.fetchone(); cur.close(); conn.close()
        if not row:
            await q.answer("Esse nome não está mais disponível.", show_alert=True); return
        await q.answer(); await _preview(q, context, row[0]); return
    pending = context.user_data.get("delnome_pending")
    if action == "cancel":
        context.user_data.pop("delnome_pending", None)
        await q.answer("Exclusão cancelada.")
        await _list_names(q); return
    if action != "confirm" or not pending or parts[2] != pending["token"] or pending["expires"] < time.time():
        await q.answer("Confirmação expirada. Abra /delnome novamente.", show_alert=True); return
    conn = get_db(); cur = conn.cursor()
    try:
        # Evita que versões novas entrem entre a conferência e o DELETE.
        cur.execute("LOCK TABLE cartas IN SHARE ROW EXCLUSIVE MODE")
        cur.execute("SELECT id FROM cartas WHERE LOWER(TRIM(nome))=LOWER(TRIM(%s)) ORDER BY id", (pending["name"],))
        ids = [r[0] for r in cur.fetchall()]
        if ids != pending["ids"]:
            conn.rollback()
            context.user_data.pop("delnome_pending", None)
            await q.answer("As versões mudaram. Revise a exclusão novamente.", show_alert=True)
            return
        cur.execute("UPDATE trocas SET status='cancelada' WHERE status='pendente' AND (carta_oferecida_id=ANY(%s) OR carta_pedida_id=ANY(%s))", (ids, ids))
        cur.execute("""DELETE FROM regras_tiers WHERE chave IN (
            SELECT 'nome:'||categoria_id||':'||COALESCE(subcategoria_id,0)||':'||COALESCE(subsubcategoria_id,0)||':'||LOWER(TRIM(nome))
            FROM cartas WHERE id=ANY(%s))""", (ids,))
        cur.execute("DELETE FROM cartas WHERE id=ANY(%s)", (ids,))
        cur.execute("DELETE FROM nome_tags_padrao WHERE nome=LOWER(TRIM(%s))", (pending["name"],))
        cur.execute("DELETE FROM liberacoes_giro WHERE LOWER(TRIM(nome))=LOWER(TRIM(%s))", (pending["name"],))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close(); conn.close()
    context.user_data.pop("delnome_pending", None)
    context.user_data.pop("ed_carta", None)
    await q.answer("Nome excluído.")
    await _send(q, f"✅ <b>{esc(pending['name'])}</b> e suas <b>{len(ids)}</b> cartas foram excluídos.", [[InlineKeyboardButton("Outros nomes", callback_data="delnome|page|0"), InlineKeyboardButton("Studio", callback_data="studio_menu")]])
