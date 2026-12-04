"""Reset global autorizado somente por confirmação do superadmin no bot."""
TABLES=('usuarios','inventario','conquistas_vitrine','conquistas_vitrine_mixes','beta_obtencoes',
        'weekly_sets','beta_market','beta_trades','beta_vip','trocas','wishlists','carta_curtidas',
        'curtidas_wishlist_auto','evento_presentes','evento_usuarios',
        'negotiation_participants','negotiation_sessions','mix_panels')

def reset_economy(get_db,today):
    conn=get_db();cur=conn.cursor()
    try:
        from .negotiations import guard
        guard(cur)
        cur.execute('LOCK TABLE '+','.join(TABLES)+' IN ACCESS EXCLUSIVE MODE')
        for table in TABLES[1:]:cur.execute('DELETE FROM '+table)
        cur.execute('UPDATE usuarios SET giros_restantes=0,aqua_coins=0,xp=0,xp_ultimo_em=NULL,carta_favorita_id=NULL,ultimo_reset=%s',(today,))
        from .beta_store import event
        event(cur,None,'economy_reset',date=today)
        conn.commit()
    except Exception:conn.rollback();raise
    finally:cur.close();conn.close()

def clear_sessions(application):
    keys=('shop','weekly_payment','weekly_quote','weekly_panel','weekly_roll_quote',
          'tradeui','doarui','sintoniza_pick','sintoniza_quote','evento_pendente','economy_reset_quote','dargiros_pendente')
    for data in application.user_data.values():
        for key in keys:data.pop(key,None)
