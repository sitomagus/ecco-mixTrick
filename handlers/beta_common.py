from contextlib import contextmanager
from html import escape
import json

S={}
def configure(namespace):S.update(namespace)

@contextmanager
def tx():
    conn=S['get_db']();cur=conn.cursor()
    try:yield cur;conn.commit()
    except Exception:conn.rollback();raise
    finally:cur.close();conn.close()

def lock_users(cur,*uids):
    cur.execute('SELECT user_id FROM usuarios WHERE user_id=ANY(%s) ORDER BY user_id FOR UPDATE',(sorted(set(uids)),))
    if len(cur.fetchall())!=len(set(uids)):raise ValueError('Uma das contas não está mais disponível.')

def catalog(cur,public=False):
    cur.execute('''SELECT c.id,c.nome,c.tier,c.file_id,c.media_type,c.event_id,
      ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id),
      cat.nome,sub.nome,ss.nome,COALESCE((SELECT array_agg(t.nome ORDER BY t.nome)
      FROM carta_tags ct JOIN tags t ON t.id=ct.tag_id WHERE ct.carta_id=c.id),'{}'),
      c.categoria_id,c.subcategoria_id,c.subsubcategoria_id
      FROM cartas c JOIN categorias cat ON cat.id=c.categoria_id
      LEFT JOIN subcategorias sub ON sub.id=c.subcategoria_id LEFT JOIN subsubcategorias ss ON ss.id=c.subsubcategoria_id
      '''+('''WHERE c.event_id IS NULL AND NOT EXISTS(SELECT 1 FROM liberacoes_giro l WHERE
      l.categoria_id=c.categoria_id AND l.subcategoria_id IS NOT DISTINCT FROM c.subcategoria_id
      AND l.subsubcategoria_id IS NOT DISTINCT FROM c.subsubcategoria_id AND l.event_id IS NOT DISTINCT FROM c.event_id
      AND lower(trim(l.nome))=lower(trim(c.nome)) AND NOT l.disponivel)
      AND (NOT ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id)
      OR EXISTS(SELECT 1 FROM liberacoes_giro l WHERE l.categoria_id=c.categoria_id
       AND l.subcategoria_id IS NOT DISTINCT FROM c.subcategoria_id
       AND l.subsubcategoria_id IS NOT DISTINCT FROM c.subsubcategoria_id AND l.event_id IS NULL
       AND lower(trim(l.nome))=lower(trim(c.nome)) AND l.disponivel)
      OR (SELECT COUNT(DISTINCT cc.tier) FROM cartas cc WHERE cc.categoria_id=c.categoria_id
       AND cc.subcategoria_id IS NOT DISTINCT FROM c.subcategoria_id
       AND cc.subsubcategoria_id IS NOT DISTINCT FROM c.subsubcategoria_id AND cc.event_id IS NULL
       AND lower(trim(cc.nome))=lower(trim(c.nome)))>=6)''' if public else '')+' ORDER BY c.id')
    keys=('id','name','tier','file_id','media_type','event_id','usa_tiers','category','sub','group','tags','cat_id','sub_id','ss_id')
    return [dict(zip(keys,r)) for r in cur.fetchall()]

def inventory(cur,uid):
    cur.execute('''SELECT i.carta_id,SUM(i.quantidade)-COALESCE((SELECT SUM(m.quantity) FROM beta_market m
      WHERE m.owner=%s AND m.card=i.carta_id AND m.active),0) FROM inventario i WHERE i.user_id=%s GROUP BY i.carta_id''',(uid,uid))
    return dict(cur.fetchall())

def transfer(cur,source,dest,items):
    for cid,n in sorted(items.items()):
        if not S['_retirar_inventario'](cur,source,cid,n):raise ValueError(f'Faltam cópias disponíveis de #{cid}. Confira as reservas no mercado.')
        if dest is not None:S['_adicionar_inventario'](cur,dest,cid,n)

def describe(items,meta):
    return '\n'.join(f"• #{cid} {escape(meta[cid]['name'][:48])} · {n}x" for cid,n in items.items())

def decode(value):return json.loads(value) if isinstance(value,str) else value

def json_items(value):return {int(k):int(v) for k,v in decode(value).items()}

def admin(uid,permission=None):
    return S['eh_editor'](uid) and (not permission or S['tem_permissao'](uid,permission))
