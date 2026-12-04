"""Resolução única das regras de tiers, usada no cadastro e consultas públicas."""


def name_key(cat, sub, ss, name):
    return f"nome:{cat}:{sub or 0}:{ss or 0}:{name.strip().lower()}"


def create_schema(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS regras_tiers(chave TEXT PRIMARY KEY, usa_tiers BOOLEAN NOT NULL);
        CREATE TABLE IF NOT EXISTS admin_ultima_midia(
            user_id BIGINT PRIMARY KEY, carta_id INTEGER REFERENCES cartas(id) ON DELETE CASCADE
        );
        CREATE OR REPLACE FUNCTION ecco_usa_tiers(
            p_cat INTEGER, p_sub INTEGER DEFAULT NULL, p_ss INTEGER DEFAULT NULL,
            p_nome TEXT DEFAULT '', p_event INTEGER DEFAULT NULL, p_skip TEXT DEFAULT ''
        ) RETURNS BOOLEAN LANGUAGE SQL STABLE AS $$
            SELECT CASE WHEN p_event IS NOT NULL THEN FALSE ELSE COALESCE(
                (SELECT r.usa_tiers FROM regras_tiers r
                 WHERE r.chave<>p_skip AND r.chave IN (
                    'nome:'||p_cat||':'||COALESCE(p_sub,0)||':'||COALESCE(p_ss,0)||':'||LOWER(TRIM(p_nome)),
                    'ss:'||p_ss, 'sub:'||p_sub, 'cat:'||p_cat)
                 ORDER BY CASE WHEN r.chave LIKE 'nome:%' THEN 0 WHEN r.chave LIKE 'ss:%' THEN 1
                    WHEN r.chave LIKE 'sub:%' THEN 2 ELSE 3 END LIMIT 1),
                (SELECT usa_tiers FROM categorias WHERE id=p_cat), TRUE) END
        $$;
    """)


def effective(cur, cat, sub=None, ss=None, name='', event=None, skip=''):
    cur.execute("SELECT ecco_usa_tiers(%s,%s,%s,%s,%s,%s)", (cat, sub, ss, name, event, skip))
    return bool(cur.fetchone()[0])


def remember_media(cur, user_id, card_id):
    cur.execute("""INSERT INTO admin_ultima_midia(user_id,carta_id) VALUES(%s,%s)
        ON CONFLICT(user_id) DO UPDATE SET carta_id=EXCLUDED.carta_id""", (user_id, card_id))
