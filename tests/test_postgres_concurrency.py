"""Integração real opt-in. Só aceita servidor loopback e cria schema descartável.

ECCO_TEST_PG_DSN=postgresql://postgres@127.0.0.1:55439/postgres
python -m unittest discover -s tests -p test_postgres_concurrency.py -v
"""
import asyncio,json,os,secrets,threading,unittest
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock,patch
from urllib.parse import urlparse
from handlers import negotiations as sessions,beta_common as common,beta_store
from handlers import trading,beta_market,transfer_safety,mix_safety,spins,security_log

DSN=os.environ.get('ECCO_TEST_PG_DSN','')

@unittest.skipUnless(DSN,'PostgreSQL isolado não solicitado')
class PostgresConcurrencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg2
        parsed=urlparse(DSN)
        if parsed.hostname not in ('127.0.0.1','localhost','::1'):
            raise ValueError('Os testes só aceitam PostgreSQL local, nunca produção.')
        cls.schema='ecco_safety_test_'+secrets.token_hex(8)
        cls.root=psycopg2.connect(DSN);cls.root.autocommit=True
        with cls.root.cursor() as cur:cur.execute('CREATE SCHEMA '+cls.schema)
        cls.connect=staticmethod(lambda:psycopg2.connect(DSN,options='-c search_path='+cls.schema+' -c statement_timeout=10000 -c lock_timeout=5000'))
        with cls.connect() as conn,conn.cursor() as cur:
            cur.execute('''CREATE TABLE usuarios(user_id BIGINT PRIMARY KEY);
            CREATE TABLE cartas(id INTEGER PRIMARY KEY,nome TEXT,event_id INTEGER);
            CREATE TABLE inventario(id BIGSERIAL PRIMARY KEY,user_id BIGINT,carta_id INTEGER,quantidade INTEGER CHECK(quantidade>=0));
            CREATE TABLE trocas(id BIGSERIAL PRIMARY KEY,remetente_id BIGINT,destinatario_id BIGINT,carta_oferecida_id INTEGER,carta_pedida_id INTEGER,status TEXT DEFAULT 'pendente',origin_chat_id BIGINT);
            ''')
            cur.execute(beta_store.SCHEMA);cur.execute(transfer_safety.SCHEMA);cur.execute(sessions.SCHEMA)
            cur.execute(mix_safety.SCHEMA);cur.execute(security_log.SCHEMA)
            cur.execute('''ALTER TABLE usuarios ADD COLUMN giros_restantes INTEGER NOT NULL DEFAULT 50;
            ALTER TABLE cartas ADD COLUMN tier INTEGER DEFAULT 1;
            ALTER TABLE cartas ADD COLUMN peso_drop INTEGER DEFAULT 1;
            ALTER TABLE cartas ADD COLUMN file_id TEXT DEFAULT 'test';
            ALTER TABLE cartas ADD COLUMN media_type TEXT DEFAULT 'photo';
            ALTER TABLE cartas ADD COLUMN categoria_id INTEGER DEFAULT 1;
            ALTER TABLE cartas ADD COLUMN subcategoria_id INTEGER;
            ALTER TABLE cartas ADD COLUMN subsubcategoria_id INTEGER;
            CREATE TABLE categorias(id INTEGER PRIMARY KEY,nome TEXT);
            INSERT INTO categorias VALUES(1,'Música'),(2,'Jogos');
            CREATE TABLE subcategorias(id INTEGER PRIMARY KEY,nome TEXT);
            INSERT INTO subcategorias VALUES(1,'Sub A'),(2,'Sub B');
            CREATE TABLE subsubcategorias(id INTEGER PRIMARY KEY,nome TEXT);
            CREATE TABLE eventos(id INTEGER PRIMARY KEY,nome TEXT);
            CREATE TABLE liberacoes_giro(categoria_id INTEGER,subcategoria_id INTEGER,subsubcategoria_id INTEGER,event_id INTEGER,nome TEXT,disponivel BOOLEAN);
            CREATE FUNCTION ecco_usa_tiers(INTEGER,INTEGER,INTEGER,TEXT,INTEGER) RETURNS BOOLEAN LANGUAGE SQL IMMUTABLE AS 'SELECT FALSE';''')
        cls.old=dict(common.S)
        common.configure(dict(get_db=cls.connect,_retirar_inventario=trading._retirar_inventario,_adicionar_inventario=trading._adicionar_inventario))
        cls.meta=[dict(id=i,name='Card '+str(i),tier=1,usa_tiers=True,event_id=None,tags=[]) for i in (1,2)]
        cls.patches=[patch.object(common,'catalog',return_value=cls.meta),patch.object(beta_market,'catalog',return_value=cls.meta)]
        from collections import Counter
        import random
        cls.patches += [patch.object(spins,'Counter',Counter,create=True),patch.object(spins,'random',random,create=True),
            patch.object(spins,'_tags_por_carta',return_value={},create=True),
            patch.object(spins,'registrar_conquistas_vitrine',return_value=([],0),create=True)]
        for p in cls.patches:p.start()

    @classmethod
    def tearDownClass(cls):
        for p in reversed(cls.patches):p.stop()
        common.S.clear();common.S.update(cls.old)
        with cls.root.cursor() as cur:cur.execute('DROP SCHEMA '+cls.schema+' CASCADE')
        cls.root.close()

    def setUp(self):
        with common.tx() as cur:
            cur.execute('TRUNCATE usuarios,cartas,inventario,trocas,beta_trades,beta_market,beta_events,transfer_receipts,negotiation_participants,negotiation_sessions,mix_panels,security_clicks,security_alerts,security_alert_clock,liberacoes_giro RESTART IDENTITY CASCADE')
            cur.execute('INSERT INTO usuarios(user_id) VALUES(1),(2),(3),(4)')
            cur.execute("INSERT INTO cartas(id,nome,event_id,subcategoria_id) VALUES(1,'A',NULL,1),(2,'B',NULL,2)")
            cur.execute('INSERT INTO inventario(user_id,carta_id,quantidade) VALUES(1,1,20),(2,2,20)')

    def start(self,source=1,dest=2,kind='donation'):
        with common.tx() as cur:return sessions.begin(cur,source,dest,kind)

    def query(self,sql,args=()):
        with common.tx() as cur:cur.execute(sql,args);return cur.fetchall()

    def stock(self):return self.query('SELECT user_id,carta_id,SUM(quantidade) FROM inventario GROUP BY user_id,carta_id ORDER BY user_id,carta_id')

    def parallel(self,functions):
        barrier=threading.Barrier(len(functions))
        def run(fn):
            barrier.wait()
            try:return fn()
            except ValueError:return False
        with ThreadPoolExecutor(max_workers=len(functions)) as pool:return list(pool.map(run,functions))

    def legacy(self):
        token=self.start(kind='trade')
        with common.tx() as cur:
            sessions.pending(cur,token,1,2,'trade')
            cur.execute('INSERT INTO trocas(remetente_id,destinatario_id,carta_oferecida_id,carta_pedida_id,session_token) VALUES(1,2,1,2,%s) RETURNING id',(token,))
            return token,cur.fetchone()[0]

    def batch(self):
        token=self.start(kind='batch')
        with common.tx() as cur:
            sessions.pending(cur,token,1,2,'batch')
            cur.execute('INSERT INTO beta_trades(sender,recipient,give,want,session_token) VALUES(1,2,%s::jsonb,%s::jsonb,%s) RETURNING id',(json.dumps({1:2}),json.dumps({2:2}),token))
            return token,cur.fetchone()[0]

    def test_crossed_starts_and_cross_flow_only_one_winner(self):
        calls=[lambda i=i:self.start(1 if i%2 else 2,2 if i%2 else 1,['trade','batch','donation','sintoniza'][i%4]) for i in range(16)]
        result=self.parallel(calls)
        self.assertEqual(sum(bool(r) for r in result),1)
        self.assertEqual(len(self.query('SELECT * FROM negotiation_participants')),2)
        with self.assertRaises(ValueError):self.start(3,2)
        self.assertTrue(self.start(3,4))

    def test_parallel_donation_replays_once(self):
        token=self.start()
        results=self.parallel([lambda:transfer_safety.atomic_donation(1,2,1,3,'same',token) for _ in range(16)])
        self.assertEqual(sum(bool(r) for r in results),1)
        self.assertEqual(self.query('SELECT SUM(quantidade) FROM inventario'),[(40,)])
        self.assertEqual(self.query('SELECT quantidade FROM inventario WHERE user_id=1 AND carta_id=1'),[(17,)])
        self.assertEqual(self.query('SELECT COUNT(*) FROM transfer_receipts'),[(1,)])
        self.assertEqual(self.query('SELECT COUNT(*) FROM negotiation_participants'),[(0,)])

    def test_failure_after_debit_rolls_back_receipt_stock_and_session(self):
        token=self.start();before=self.stock()
        with patch.dict(common.S,{'_adicionar_inventario':lambda *a:(_ for _ in ()).throw(RuntimeError('injected'))}):
            with self.assertRaises(RuntimeError):transfer_safety.atomic_donation(1,2,1,3,'retry',token)
        self.assertEqual(self.stock(),before)
        self.assertEqual(self.query('SELECT COUNT(*) FROM transfer_receipts'),[(0,)])
        self.assertEqual(self.query('SELECT status FROM negotiation_sessions'),[('active',)])
        self.assertTrue(transfer_safety.atomic_donation(1,2,1,3,'retry',token))

    def test_sender_and_recipient_simultaneous_accept(self):
        _,ident=self.legacy()
        results=self.parallel([lambda actor=actor:transfer_safety.atomic_legacy_trade(ident,actor,'aceitar') for actor in [1,2]*8])
        self.assertEqual(sum(bool(r) for r in results),1)
        self.assertEqual(self.query('SELECT status FROM trocas'),[('aceita',)])
        self.assertEqual(self.stock(),[(1,1,19),(1,2,1),(2,1,1),(2,2,19)])

    def test_cancel_racing_accept_has_one_outcome(self):
        token,ident=self.legacy()
        a,b=self.parallel([lambda:transfer_safety.atomic_legacy_trade(ident,2,'aceitar'),lambda:sessions.cancel(1,token)])
        self.assertNotEqual(bool(a),bool(b))
        self.assertEqual(self.query('SELECT SUM(quantidade) FROM inventario'),[(40,)])
        self.assertEqual(self.query('SELECT COUNT(*) FROM negotiation_participants'),[(0,)])

    def test_expiry_restart_and_old_confirmation_cannot_use_new_session(self):
        old=self.start()
        self.query("UPDATE negotiation_sessions SET expires=clock_timestamp()-interval '1 second' RETURNING token")
        fresh=self.start(2,1,'trade')
        with self.assertRaises(ValueError):transfer_safety.atomic_donation(1,2,1,1,'old',old)
        self.assertFalse(sessions.cancel(1,old))
        self.assertEqual(self.query('SELECT DISTINCT token FROM negotiation_participants'),[(fresh,)])
        self.assertTrue(sessions.cancel(2))

    def test_batch_repeated_accept_is_once(self):
        _,ident=self.batch()
        def accept():
            q=NS(data=f'btrade|accept|{ident}',from_user=NS(id=2),answer=AsyncMock(),edit_message_text=AsyncMock())
            asyncio.run(beta_market.callback_trade(NS(callback_query=q),NS(bot=NS(send_message=AsyncMock()))));return True
        results=self.parallel([accept for _ in range(12)])
        self.assertEqual(sum(bool(r) for r in results),1)
        self.assertEqual(self.stock(),[(1,1,18),(1,2,2),(2,1,2),(2,2,18)])

    def test_missing_stock_reverts_both_sides(self):
        _,ident=self.legacy()
        self.query('DELETE FROM inventario WHERE user_id=2 RETURNING id');before=self.stock()
        with self.assertRaises(ValueError):transfer_safety.atomic_legacy_trade(ident,2,'aceitar')
        self.assertEqual(self.stock(),before)
        self.assertEqual(self.query('SELECT status FROM trocas'),[('pendente',)])

    def test_unrelated_user_cannot_release_session(self):
        token=self.start()
        self.assertFalse(sessions.cancel(3,token))
        with common.tx() as cur:
            with self.assertRaises(ValueError):sessions.require(cur,token,2,1,'donation')
        self.assertEqual(len(self.query('SELECT * FROM negotiation_participants')),2)

    def test_proposal_cannot_be_created_twice_for_one_draft(self):
        token=self.start(kind='batch')
        with common.tx() as cur:sessions.pending(cur,token,1,2,'batch')
        with self.assertRaises(ValueError):
            with common.tx() as cur:sessions.pending(cur,token,1,2,'batch')

    def panel(self,mid=100):
        token=mix_safety.open_panel(1);mix_safety.bind(1,token,10,mid);return token

    def spin(self,mid=100,n=5,sub=None):
        return spins._settle_spins(NS(id=1),10,mid,1,sub,None,n)

    def test_mix_autoclicks_charge_and_credit_once(self):
        self.panel();before=sum(r[2] for r in self.stock())
        results=self.parallel([lambda:self.spin() for _ in range(20)])
        self.assertEqual(sum(bool(r) for r in results),1)
        self.assertEqual(self.query('SELECT giros_restantes FROM usuarios WHERE user_id=1'),[(45,)])
        self.assertEqual(sum(r[2] for r in self.stock()),before+5)
        self.assertEqual(self.query('SELECT SUM(quantidade) FROM beta_obtencoes'),[(5,)])

    def test_new_mix_panel_invalidates_old_one_and_subcategories(self):
        self.panel(100);self.panel(101)
        for mid,sub in [(100,None),(101,1)]:
            with self.assertRaises(ValueError):self.spin(mid,sub=sub)
        self.assertEqual(self.query('SELECT giros_restantes FROM usuarios WHERE user_id=1'),[(50,)])
        self.assertEqual(self.spin(101)['qtd_efetiva'],5)

    def test_mix_category_includes_subs_but_excludes_private_and_other_categories(self):
        self.panel()
        self.query("INSERT INTO cartas(id,nome,categoria_id) VALUES(3,'Private',1),(4,'Other',2) RETURNING id")
        self.query("INSERT INTO liberacoes_giro(categoria_id,nome,disponivel) VALUES(1,'Private',FALSE) RETURNING nome")
        result=self.spin(n=50)
        self.assertEqual(set(result['mapa_cartas']),{1,2})
        self.assertEqual(result['qtd_efetiva'],50)

    def test_failed_mix_rolls_back_panel_receipt_wallet_and_inventory(self):
        self.panel();before=self.stock()
        with patch.object(spins,'registrar_conquistas_vitrine',side_effect=RuntimeError('injected')):
            with self.assertRaises(RuntimeError):self.spin()
        self.assertEqual(self.stock(),before)
        self.assertEqual(self.query('SELECT active FROM mix_panels'),[(True,)])
        self.assertEqual(self.query('SELECT COUNT(*) FROM transfer_receipts'),[(0,)])
        self.assertEqual(self.spin()['qtd_efetiva'],5)

    def test_click_burst_is_logged_during_other_account_transactions(self):
        def click(i):
            q=NS(id='click'+str(i),data='rqtd|1|all|all|5|1',from_user=NS(id=1,username='local'),
                message=NS(chat=NS(id=10),message_id=100,reply_markup=None))
            return lambda:security_log.record(q,security_log.identity(q)) or True
        self.parallel([click(i) for i in range(40)])
        self.assertEqual(self.query('SELECT COUNT(*) FROM security_clicks'),[(40,)])
        self.assertEqual(self.query('SELECT COUNT(*) FROM security_alerts'),[(1,)])

    def test_telegram_response_lost_after_commit_cannot_repeat_mix(self):
        self.panel()
        # Usa a transação real; só o Telegram e a decoração da resposta são simulados.
        values=dict(GIROS_EM_ANDAMENTO=set(),verificar_usuario=lambda *a:50,obter_apelido=lambda *a:('Local',True),
            renderizar_template=lambda *a,**k:'Resultado',obter_texto_publico=lambda *a:'',
            TIERS_CONFIG={1:{'nome':'T1','curto':'T1'}},obter_emoji_tier=lambda *a:'T1',
            formatar_local_carta=lambda *a:('1','Música'),_texto_recompensas_vitrine=lambda *a:'',
            _texto_tags=lambda *a:'',enviar_midia_carta=AsyncMock(side_effect=RuntimeError('resposta perdida')))
        with ExitStack() as stack:
            for key,value in values.items():stack.enter_context(patch.object(spins,key,value,create=True))
            panel=NS(message_id=100,reply_text=AsyncMock())
            with self.assertRaises(RuntimeError):
                asyncio.run(spins._processar_giros_core(NS(id=1,username='local'),10,None,panel,panel,NS(),cat_id=1,qtd_giros=5))
            self.assertFalse(values['GIROS_EM_ANDAMENTO'])
        with self.assertRaises(ValueError):self.spin()
        self.assertEqual(self.query('SELECT giros_restantes FROM usuarios WHERE user_id=1'),[(45,)])
        self.assertEqual(self.query('SELECT SUM(quantidade) FROM beta_obtencoes'),[(5,)])

    def test_sintoniza_parallel_confirmations_settle_once(self):
        token=self.start(kind='sintoniza')
        self.query("INSERT INTO beta_market(owner,card,quantity) VALUES(2,2,3) RETURNING id")
        def confirm():
            message=NS(chat=NS(id=10),message_id=120,reply_text=AsyncMock())
            q=NS(message=message)
            update=NS(effective_user=NS(id=1),effective_message=message,callback_query=q)
            asyncio.run(beta_market.market_trade(update,NS(args=['1,','1','-','2']),token));return True
        results=self.parallel([confirm for _ in range(12)])
        self.assertEqual(sum(bool(r) for r in results),1)
        self.assertEqual(self.stock(),[(1,1,19),(1,2,1),(2,1,1),(2,2,19)])
        self.assertEqual(self.query('SELECT quantity FROM beta_market'),[(2,)])

    def test_blocked_confirmation_alert_uses_received_click_count(self):
        q=NS(id='one',data='rqtd|1|all|all|5|1',from_user=NS(id=1,username='local'),
            message=NS(chat=NS(id=10),message_id=100,reply_markup=None))
        flow,action,operation,button=security_log.identity(q)
        security_log.record(q,(flow,action,operation,button))
        details=dict(user=1,operation=operation,reason='painel_mix_antigo_ou_consumido')
        self.assertTrue(transfer_safety.record_blocked(details))
        self.assertFalse(transfer_safety.record_blocked(details))
        self.assertEqual(self.query("SELECT (details->>'clicks_10s')::int FROM security_alerts"),[(1,)])
