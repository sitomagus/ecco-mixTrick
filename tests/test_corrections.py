"""Regressões do reset, acervo antigo, ícones e loja sem Chromium; sem produção."""
import base64,io,json,sqlite3,unittest
from types import SimpleNamespace as NS
from unittest.mock import patch,AsyncMock
from PIL import Image
from test_shop import Connection,run
from handlers import economy_reset,admin_studio,vitrine,studio_check,weekly,public_updates
from handlers.beta_common import S

class Cursor:
    def __init__(self,conn):self.conn=conn;self.cur=conn.db.cursor()
    def execute(self,sql,args=()):
        if sql.startswith('SET LOCAL '):return
        if sql.startswith('LOCK TABLE'):self.conn.locked=True;return
        if sql.startswith('SELECT pg_advisory_xact_lock'):return
        if self.conn.fail and sql=='DELETE FROM beta_obtencoes':raise RuntimeError('injected')
        self.cur.execute(sql.replace('%s','?').replace('::jsonb',''),args)
    def close(self):self.cur.close()

class ResetConnection:
    def __init__(self):
        self.db=sqlite3.connect(':memory:');self.locked=False;self.fail=False
        self.db.execute('CREATE TABLE usuarios(user_id INTEGER,giros_restantes INTEGER,aqua_coins INTEGER,xp INTEGER,xp_ultimo_em TEXT,carta_favorita_id INTEGER,ultimo_reset TEXT)')
        self.db.execute("INSERT INTO usuarios VALUES(1,123,450,99,'old',7,'2000-01-01')")
        for table in economy_reset.TABLES[1:]:
            self.db.execute('CREATE TABLE '+table+'(payload INTEGER)');self.db.execute('INSERT INTO '+table+' VALUES(1)')
        self.db.execute('CREATE TABLE beta_events(version TEXT,user_id INTEGER,kind TEXT,details TEXT)')
        self.db.execute('CREATE TABLE cartas(id INTEGER,nome TEXT)');self.db.execute("INSERT INTO cartas VALUES(7,'Miku')")
        self.db.commit()
    def cursor(self):return Cursor(self)
    def commit(self):self.db.commit()
    def rollback(self):self.db.rollback()
    def close(self):pass

class ResetTests(unittest.TestCase):
    def test_full_reset_zeroes_economy_and_preserves_catalog_accounts(self):
        conn=ResetConnection();self.addCleanup(conn.db.close)
        economy_reset.reset_economy(lambda:conn,'2026-12-04')
        self.assertTrue(conn.locked)
        self.assertEqual(conn.db.execute('SELECT * FROM usuarios').fetchone(),(1,0,0,0,None,None,'2026-12-04'))
        for table in economy_reset.TABLES[1:]:self.assertEqual(conn.db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],0)
        self.assertEqual(conn.db.execute('SELECT nome FROM cartas').fetchone()[0],'Miku')
        self.assertEqual(conn.db.execute('SELECT kind FROM beta_events').fetchone()[0],'economy_reset')

    def test_failure_rolls_back_every_deleted_table(self):
        conn=ResetConnection();self.addCleanup(conn.db.close);conn.fail=True
        with self.assertRaises(RuntimeError):economy_reset.reset_economy(lambda:conn,'2026-12-04')
        self.assertEqual(conn.db.execute('SELECT COUNT(*) FROM inventario').fetchone()[0],1)
        self.assertEqual(conn.db.execute('SELECT aqua_coins FROM usuarios').fetchone()[0],450)

    def test_old_confirmation_never_executes_reset(self):
        q=NS(from_user=NS(id=99),data='deleteall|confirm',answer=AsyncMock())
        with patch.object(admin_studio,'SUPER_ADMINS',[99]),patch.object(economy_reset,'reset_economy') as reset:
            run(admin_studio.callback_deleteall(NS(callback_query=q),NS(user_data={})))
        reset.assert_not_called();q.answer.assert_awaited_once()

    def test_reset_invalidates_economic_menus_only(self):
        app=NS(user_data={1:{'weekly_quote':'old','shop':'old','music_delete':'preference','public_edit':3}})
        economy_reset.clear_sessions(app)
        self.assertEqual(app.user_data[1],{'music_delete':'preference','public_edit':3})

class VitrineTests(unittest.TestCase):
    def test_legacy_stock_displays_without_creating_bonus_history(self):
        conn=Connection();self.addCleanup(conn.db.close)
        conn.db.executescript('CREATE TABLE beta_obtencoes(user_id INTEGER,carta_id INTEGER,quantidade INTEGER);CREATE TABLE conquistas_vitrine_mixes(user_id INTEGER,carta_id INTEGER,recompensa_mixes INTEGER);UPDATE inventario SET quantidade=50 WHERE id=1;UPDATE inventario SET quantidade=10 WHERE id=2;')
        rows=vitrine._listar_cartas_vitrine(conn.cursor(),1)
        self.assertEqual({r[0] for r in rows},{1,2,3})
        self.assertTrue(all(r[4]==0 and r[6]==0 for r in rows))
        self.assertEqual(conn.db.execute('SELECT COUNT(*) FROM beta_obtencoes').fetchone()[0],0)
        self.assertEqual(conn.db.execute('SELECT COUNT(*) FROM conquistas_vitrine_mixes').fetchone()[0],0)
        self.assertEqual(conn.wallet(),(186,10))

class PresentationTests(unittest.TestCase):
    def test_premium_tier_survives_html_with_colored_fallback(self):
        with patch.dict(S,{'obter_emoji_tier':lambda t:'<tg-emoji emoji-id="123">👤</tg-emoji>'}):
            text=studio_check.format_check('X < Y [[tier:2]] T2 #7')
        self.assertIn('X &lt; Y',text);self.assertIn('<tg-emoji emoji-id="123">🩷</tg-emoji>',text)
        self.assertEqual(studio_check.format_check('[[tier:6]] SS+',html=False),'🟪 SS+')

    def test_channel_article_is_detailed_and_independent(self):
        release=next(r for r in reversed(__import__('json').loads((__import__('pathlib').Path('updates.json')).read_text(encoding='utf-8'))['releases']) if r.get('public_article'))
        self.assertGreater(len(release['public_article']),len(release['public_summary'])*3)
        self.assertLess(len(release['public_article']),3500)

class WeeklyTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_browser_still_sends_official_shop_and_out(self):
        buf=io.BytesIO();Image.new('RGB',(300,400),'#ff5577').save(buf,'PNG')
        art='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
        card=dict(id=1,name='Miku',effective_tier=2,price=40,pay=3,bought=True,token='x')
        target=NS(photo=None,reply_photo=AsyncMock(return_value=NS(message_id=8)))
        ctx=NS(bot=NS(),user_data={})
        with patch.object(weekly,'tier_icon',return_value='🩷'),patch.object(weekly,'get_set',return_value=('2026-11-30',[card])),patch.object(weekly,'art',new=AsyncMock(return_value=art)),patch('music.runtime.render',new=AsyncMock(side_effect=RuntimeError('Chromium unavailable'))):
            await weekly.show(target,ctx,1)
        target.reply_photo.assert_awaited_once()
        image=Image.open(target.reply_photo.call_args.args[0]);self.assertEqual(image.size,(1800,700))
        self.assertIn('OUT',target.reply_photo.call_args.kwargs['caption'])
        self.assertEqual(ctx.user_data['weekly_panel'].message_id,8)

if __name__=='__main__':unittest.main()
