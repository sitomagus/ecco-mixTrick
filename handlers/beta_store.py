"""Registro contábil e progresso prospectivo, na transação da operação."""
import json
from .beta_rules import VERSION

SCHEMA='''
CREATE TABLE IF NOT EXISTS beta_obtencoes(
 user_id BIGINT REFERENCES usuarios(user_id) ON DELETE CASCADE,
 carta_id INTEGER REFERENCES cartas(id) ON DELETE CASCADE,quantidade BIGINT NOT NULL CHECK(quantidade>=0),
 PRIMARY KEY(user_id,carta_id));
CREATE TABLE IF NOT EXISTS beta_events(
 id BIGSERIAL PRIMARY KEY,at TIMESTAMPTZ NOT NULL DEFAULT now(),version TEXT NOT NULL,
 user_id BIGINT REFERENCES usuarios(user_id) ON DELETE SET NULL,kind TEXT NOT NULL,
 details JSONB NOT NULL DEFAULT '{}');
CREATE INDEX IF NOT EXISTS beta_events_date ON beta_events(at);
CREATE TABLE IF NOT EXISTS beta_test_accounts(user_id BIGINT PRIMARY KEY REFERENCES usuarios(user_id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS weekly_sets(
 user_id BIGINT REFERENCES usuarios(user_id) ON DELETE CASCADE,week TEXT,
 offers JSONB NOT NULL,PRIMARY KEY(user_id,week));
CREATE TABLE IF NOT EXISTS beta_vip(
 user_id BIGINT PRIMARY KEY REFERENCES usuarios(user_id) ON DELETE CASCADE,
 expires TIMESTAMPTZ NOT NULL,cycle TEXT NOT NULL,rerolls INTEGER NOT NULL DEFAULT 3 CHECK(rerolls>=0));
CREATE TABLE IF NOT EXISTS beta_trades(
 id BIGSERIAL PRIMARY KEY,sender BIGINT REFERENCES usuarios(user_id) ON DELETE CASCADE,
 recipient BIGINT REFERENCES usuarios(user_id) ON DELETE CASCADE,give JSONB,want JSONB,status TEXT NOT NULL DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS beta_market(
 id BIGSERIAL PRIMARY KEY,owner BIGINT REFERENCES usuarios(user_id) ON DELETE CASCADE,
 card INTEGER REFERENCES cartas(id) ON DELETE CASCADE,quantity INTEGER CHECK(quantity>=0),
 accepted TEXT NOT NULL DEFAULT '',active BOOLEAN NOT NULL DEFAULT TRUE);
CREATE TABLE IF NOT EXISTS beta_owners(chat BIGINT,message BIGINT,owner BIGINT,PRIMARY KEY(chat,message));
CREATE TABLE IF NOT EXISTS public_drafts(
 id BIGSERIAL PRIMARY KEY,release TEXT,owner BIGINT,body TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'draft',channel_message BIGINT);
CREATE TABLE IF NOT EXISTS public_seen(user_id BIGINT REFERENCES usuarios(user_id) ON DELETE CASCADE,
 release TEXT,PRIMARY KEY(user_id,release));
'''

def event(cur,uid,kind,**details):
    cur.execute('INSERT INTO beta_events(version,user_id,kind,details) VALUES(%s,%s,%s,%s::jsonb)',
                (VERSION,uid,kind,json.dumps(details,ensure_ascii=False)))

def obtained(cur,uid,counts,metadata=None):
    for cid,n in counts.items():
        cur.execute('''INSERT INTO beta_obtencoes(user_id,carta_id,quantidade) VALUES(%s,%s,%s)
        ON CONFLICT(user_id,carta_id) DO UPDATE SET quantidade=beta_obtencoes.quantidade+EXCLUDED.quantidade''',(uid,cid,n))
        event(cur,uid,'drop',card=cid,quantity=n,**((metadata or {}).get(cid,{})))

def initialize(get_db):
    conn=get_db();cur=conn.cursor()
    try:
        cur.execute(SCHEMA)
        from .beta_diagnostics import SCHEMA as USAGE_SCHEMA
        cur.execute(USAGE_SCHEMA)
        from .security_log import SCHEMA as SECURITY_SCHEMA
        cur.execute(SECURITY_SCHEMA)
        from .transfer_safety import SCHEMA as TRANSFER_SCHEMA
        cur.execute(TRANSFER_SCHEMA)
        from .negotiations import SCHEMA as NEGOTIATION_SCHEMA
        cur.execute(NEGOTIATION_SCHEMA)
        from .mix_safety import SCHEMA as MIX_SCHEMA
        cur.execute(MIX_SCHEMA)
        cur.execute("INSERT INTO bot_migrations(versao) VALUES('beta-mix-ledger-v2') ON CONFLICT DO NOTHING")
        conn.commit()
    except Exception:conn.rollback();raise
    finally:cur.close();conn.close()
