"""Conteúdo dos testes novos, copiado para o repositório pelo script de preparação."""
import copy
from contextlib import contextmanager
from datetime import datetime,timezone,timedelta
import json
import random
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch,AsyncMock

from test_shop import Connection,run
from handlers import beta_common as common,beta_rules as rules,beta_store as store
from handlers import weekly,beta_market as market,button_guard as guard,public_updates as news
from handlers import trading,vitrine
from telegram.ext import ApplicationHandlerStop


def meta():
    return {i:dict(id=i,name=f'Card {i}',tier=t,event_id=None,usa_tiers=True,tags=['Liyue'])
            for i,t in [(1,1),(2,5),(3,6),(5,3),(7,1),(8,6),(9,2)]}


class RuleTests(unittest.TestCase):
    def test_tier_probability_is_independent_of_number_of_ids(self):
        def card(cid,tier):return (cid,'','','','','','','',tier)
        small=[card(t,t) for t in range(1,7)]
        large=small+[card(100+i,1) for i in range(200)]
        left=rules.draw(small,5000,random.Random(7))
        right=rules.draw(large,5000,random.Random(7))
        # Two different catalog sizes still follow the intended tier distribution.
        for values in (left,right):
            self.assertTrue(.44<sum(c[8]==1 for c in values)/5000<.52)
            self.assertTrue(.020<sum(c[8]==5 for c in values)/5000<.040)
        with self.assertRaises(ValueError):rules.draw([card(1,6)],1)

    def test_ss_gate_and_missing_tiers(self):
        cards=[(1,None,None,None,None,None,None,None,5),(2,None,None,None,None,None,None,None,6)]
        rng=NS(random=lambda:0,choice=lambda xs:xs[0])
        self.assertEqual(rules.draw(cards,1,rng)[0][0],2)
        self.assertTrue(all(c[8]==5 for c in rules.draw(cards[:1],100)))

    def test_offers_unique_no_events_and_ss_not_forced(self):
        cards=list(meta().values())+[dict(id=99,name='Event',tier=6,event_id=1,usa_tiers=True)]
        for seed in range(50):
            offers=rules.offers(cards,random.Random(seed))
            self.assertEqual(len({c['id'] for c in offers}),len(offers))
            self.assertTrue(all(c['id']!=99 for c in offers))
            self.assertTrue(all(c['effective_tier']!=6 for c in offers[:4]))
        self.assertEqual(rules.offers([meta()[3]]),[])
        self.assertEqual(rules.offers_for_slots([meta()[1]], [4])[0]['effective_tier'],1)

    def test_equivalence_keeps_special_pools_separate(self):
        data=meta();data[11]=dict(tier=1,usa_tiers=True,event_id=1)
        data[12]=dict(tier=1,usa_tiers=True,event_id=2)
        self.assertTrue(rules.equivalent({1:2},{9:1},data))
        self.assertTrue(rules.equivalent({3:1},{8:1},data))
        self.assertFalse(rules.equivalent({3:1},{2:16},data))
        self.assertFalse(rules.equivalent({11:1},{12:1},data))
        self.assertEqual(rules.parse_items('699x2, #700;699'),{699:3,700:1})
        for text in ('699x0','-1','x',''):
            with self.assertRaises(ValueError):rules.parse_items(text)

    def test_week_rolls_at_sao_paulo_midnight(self):
        self.assertEqual(rules.week_key(datetime(2026,12,7,2,59,tzinfo=timezone.utc)),'2026-11-30')
        self.assertEqual(rules.week_key(datetime(2026,12,7,3,0,tzinfo=timezone.utc)),'2026-12-07')


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.conn=Connection();db=self.conn.db
        db.executescript('''
        CREATE TABLE weekly_sets(user_id INTEGER,week TEXT,offers TEXT,PRIMARY KEY(user_id,week));
        CREATE TABLE beta_obtencoes(user_id INTEGER,carta_id INTEGER,quantidade INTEGER,PRIMARY KEY(user_id,carta_id));
        CREATE TABLE public_drafts(id INTEGER PRIMARY KEY,release TEXT,owner INTEGER,body TEXT,status TEXT DEFAULT 'draft',channel_message INTEGER);
        CREATE TABLE beta_trades(id INTEGER PRIMARY KEY,sender INTEGER,recipient INTEGER,give TEXT,want TEXT,status TEXT DEFAULT 'pending',session_token TEXT);
        ''')
        self.before=dict(common.S)
        common.configure(dict(get_db=lambda:self.conn,_retirar_inventario=trading._retirar_inventario,
                              _adicionar_inventario=trading._adicionar_inventario))
        self.ctx=NS(user_data={},bot=NS(send_message=AsyncMock(return_value=NS(message_id=44))))
        self.msg=NS(reply_text=AsyncMock(),reply_photo=AsyncMock(),chat=NS(id=1),message_id=99)
        self.q=NS(data='',from_user=NS(id=1),message=self.msg,answer=AsyncMock(),edit_message_reply_markup=AsyncMock(),edit_message_text=AsyncMock())
        self.update=NS(callback_query=self.q,effective_user=self.q.from_user,effective_message=self.msg)
        self.week=rules.week_key()
        c=dict(meta()[7],price=20,pay=3,effective_tier=1,bought=False,token='token')
        db.execute('INSERT INTO weekly_sets VALUES(?,?,?)',(1,self.week,json.dumps([c])));db.commit()
        self.patches=[patch.object(weekly,'catalog',side_effect=lambda cur,public=False:list(meta().values())),
                      patch.object(market,'catalog',side_effect=lambda cur,public=False:list(meta().values())),
                      patch.object(weekly,'show',new=AsyncMock())]
        for p in self.patches:p.start()

    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        common.S.clear();common.S.update(self.before);self.conn.db.close()

    def buy(self,items=None):
        self.ctx.user_data['weekly_quote']=('once',self.week,0,'token',items)
        self.q.data='weeklybuy|once';run(weekly.callback(self.update,self.ctx))

    def test_coin_purchase_is_atomic_and_does_not_advance_vitrine(self):
        self.buy()
        self.assertEqual(self.conn.wallet()[0],166)
        self.assertEqual(self.conn.db.execute('SELECT quantidade FROM inventario WHERE carta_id=7').fetchone(),(1,))
        self.assertEqual(self.conn.db.execute('SELECT COUNT(*) FROM beta_obtencoes').fetchone()[0],0)
        with self.assertRaises(ValueError):self.buy()
        self.assertEqual(self.conn.wallet()[0],166)

    def test_card_payment_revalidates_reservations_and_rolls_back(self):
        self.conn.db.execute("INSERT INTO beta_market VALUES(1,1,1,29,'',TRUE)");self.conn.commit()
        with self.assertRaises(ValueError):self.buy({1:3})
        self.assertEqual(self.conn.db.execute('SELECT quantidade FROM inventario WHERE id=1').fetchone()[0],30)
        self.conn.db.execute('UPDATE beta_market SET active=FALSE');self.conn.commit()
        self.buy({1:3})
        self.assertEqual(self.conn.db.execute('SELECT quantidade FROM inventario WHERE id=1').fetchone()[0],27)
        self.assertEqual(self.conn.wallet()[0],186)

    def test_wrong_tier_and_partial_transfer_never_consume(self):
        with self.assertRaises(ValueError):self.buy({2:3})
        with patch.dict(common.S,{'_adicionar_inventario':lambda *args:(_ for _ in ()).throw(RuntimeError('injected'))}):
            with self.assertRaises(RuntimeError):self.buy({1:3})
        self.assertEqual(self.conn.db.execute('SELECT quantidade FROM inventario WHERE id=1').fetchone()[0],30)
        self.assertFalse(json.loads(self.conn.db.execute('SELECT offers FROM weekly_sets').fetchone()[0])[0]['bought'])

    def test_reroll_confirmation_is_single_use(self):
        self.q.data='weeklyrollok|stale'
        with self.assertRaises(ValueError):run(weekly.callback(self.update,self.ctx))
        self.q.data='weeklyroll|'+self.week;run(weekly.callback(self.update,self.ctx))
        nonce=self.ctx.user_data['weekly_roll_quote'][0]
        self.q.data='weeklyrollok|'+nonce
        # No VIP table is needed: first attempt reaches DB, second must not.
        with patch.object(weekly,'tx',side_effect=RuntimeError('reached db')):
            with self.assertRaises(RuntimeError):run(weekly.callback(self.update,self.ctx))
            with self.assertRaises(ValueError):run(weekly.callback(self.update,self.ctx))

    def test_ledger_accumulates_obtained_even_after_stock_is_sold(self):
        with common.tx() as cur:store.obtained(cur,1,{1:49})
        self.conn.db.execute('UPDATE inventario SET quantidade=0 WHERE carta_id=1');self.conn.commit()
        with common.tx() as cur:store.obtained(cur,1,{1:1})
        self.assertEqual(self.conn.db.execute('SELECT quantidade FROM beta_obtencoes').fetchone()[0],50)
        # Every non-mix path exits before any query/award.
        cur=NS(execute=lambda *args: self.fail('non-mix award queried ledger'))
        self.assertEqual(vitrine.registrar_conquistas_vitrine(cur,1,[1]),([],0))

    def test_expired_week_or_bought_offer_cannot_pay(self):
        with common.tx() as cur:
            with self.assertRaises(ValueError):weekly.validate_offer(cur,1,'2000-01-03',0,'token')
        self.buy()
        with common.tx() as cur:
            with self.assertRaises(ValueError):weekly.validate_offer(cur,1,self.week,0,'token')

    def test_trade_checks_original_stock_before_receiving_same_id(self):
        self.conn.db.execute('INSERT INTO beta_trades(sender,recipient,give,want) VALUES(1,2,?,?)',(json.dumps({1:30}),json.dumps({1:30})))
        self.conn.commit();self.q.from_user.id=2;self.q.data='btrade|accept|1'
        with self.assertRaises(ValueError):run(market.callback_trade(self.update,self.ctx))
        self.assertEqual(self.conn.db.execute('SELECT status FROM beta_trades').fetchone()[0],'pending')

    def test_publication_requires_owner_and_never_replays(self):
        self.conn.db.execute("INSERT INTO public_drafts VALUES(1,'release',1,'<b>Texto</b>','draft',NULL)");self.conn.commit()
        self.q.data='newspost|1|'+news.digest('<b>Texto</b>')
        with patch.object(news,'admin',return_value=True):
            self.q.from_user.id=2
            with self.assertRaises(ValueError):run(news.callback(self.update,self.ctx))
            self.ctx.bot.send_message.assert_not_called()
            self.q.from_user.id=1;run(news.callback(self.update,self.ctx))
            self.ctx.bot.send_message.assert_awaited_once()
            with self.assertRaises(ValueError):run(news.callback(self.update,self.ctx))

    def test_uncertain_publication_is_not_retried(self):
        self.conn.db.execute("INSERT INTO public_drafts VALUES(1,'release',1,'Text','draft',NULL)");self.conn.commit()
        self.q.data='newspost|1|'+news.digest('Text');self.ctx.bot.send_message.side_effect=TimeoutError()
        with patch.object(news,'admin',return_value=True):
            run(news.callback(self.update,self.ctx))
            with self.assertRaises(ValueError):run(news.callback(self.update,self.ctx))
        self.assertEqual(self.conn.db.execute('SELECT status FROM public_drafts').fetchone()[0],'publishing')


    def test_vitrine_awards_only_ledger_threshold_once(self):
        self.conn.db.execute('CREATE TABLE conquistas_vitrine_mixes(user_id INTEGER,carta_id INTEGER,tier INTEGER,corte INTEGER,recompensa_mixes INTEGER,PRIMARY KEY(user_id,carta_id))')
        with common.tx() as cur:store.obtained(cur,1,{1:49})
        with common.tx() as cur:
            self.assertEqual(vitrine.registrar_conquistas_vitrine(cur,1,obtido_em_mix=True),([],0))
        with common.tx() as cur:
            store.obtained(cur,1,{1:1})
            awards,total=vitrine.registrar_conquistas_vitrine(cur,1,obtido_em_mix=True)
        self.assertEqual(total,5);self.assertEqual(awards[0]['carta_id'],1)
        with common.tx() as cur:
            self.assertEqual(vitrine.registrar_conquistas_vitrine(cur,1,obtido_em_mix=True),([],0))
        self.assertEqual(self.conn.wallet()[1],15)

    def test_market_transfer_releases_only_its_reservation_and_cannot_repeat(self):
        self.conn.db.execute('INSERT INTO inventario VALUES(8,2,9,1)')
        self.conn.db.execute("INSERT INTO beta_market VALUES(1,2,9,1,'Liyue',TRUE)");self.conn.commit()
        self.ctx.args=['1,','1x2','-','9']
        from handlers.negotiations import begin
        with common.tx() as cur:self.session=begin(cur,1,2,'sintoniza')
        run(market.market_trade(self.update,self.ctx,self.session))
        self.assertEqual(self.conn.db.execute('SELECT quantidade FROM inventario WHERE user_id=1 AND carta_id=1').fetchone()[0],28)
        self.assertEqual(self.conn.db.execute('SELECT quantidade FROM inventario WHERE user_id=1 AND carta_id=9').fetchone()[0],1)
        self.assertEqual(self.conn.db.execute('SELECT quantity,active FROM beta_market').fetchone(),(0,0))
        with self.assertRaises(ValueError):run(market.market_trade(self.update,self.ctx,self.session))
        self.assertEqual(self.conn.db.execute('SELECT COUNT(*) FROM beta_obtencoes').fetchone()[0],0)

    def test_market_partial_failure_rolls_back_stock_and_reservation(self):
        self.conn.db.execute('INSERT INTO inventario VALUES(8,2,9,1)')
        self.conn.db.execute("INSERT INTO beta_market VALUES(1,2,9,1,'',TRUE)");self.conn.commit()
        self.ctx.args=['1,','1x2','-','9']
        from handlers.negotiations import begin
        with common.tx() as cur:self.session=begin(cur,1,2,'sintoniza')
        with patch.dict(common.S,{'_adicionar_inventario':lambda *a:(_ for _ in ()).throw(RuntimeError('injected'))}):
            with self.assertRaises(RuntimeError):run(market.market_trade(self.update,self.ctx,self.session))
        self.assertEqual(self.conn.db.execute('SELECT quantity,active FROM beta_market').fetchone(),(1,1))
        self.assertEqual(self.conn.db.execute('SELECT quantidade FROM inventario WHERE id=1').fetchone()[0],30)

    def test_old_public_preview_cannot_publish_an_edited_body(self):
        self.conn.db.execute("INSERT INTO public_drafts VALUES(1,'release',1,'New text','draft',NULL)");self.conn.commit()
        self.q.data='newspost|1|'+news.digest('Old text')
        with patch.object(news,'admin',return_value=True):
            with self.assertRaises(ValueError):run(news.callback(self.update,self.ctx))
        self.ctx.bot.send_message.assert_not_called()
        self.assertEqual(self.conn.db.execute('SELECT status FROM public_drafts').fetchone()[0],'draft')


class StudioTests(unittest.TestCase):
    def test_quick_create_without_media_enters_continuous_mode(self):
        from handlers import card_studio as studio
        loc=dict(nome='Teste',cat_id=1,cat_nome='Jogos',sub_id=2,sub_nome='Project Sekai',subsub_id=None,subsub_nome=None)
        cur=NS(execute=lambda *a:None,fetchone=lambda:None,close=lambda:None)
        conn=NS(cursor=lambda:cur,close=lambda:None)
        user=NS(id=99);msg=NS(reply_to_message=None,reply_text=AsyncMock())
        update=NS(effective_message=msg,effective_user=user)
        ctx=NS(args=['Teste,','Project Sekai,','1','#VirtualSinger'],user_data={})
        with patch.object(studio,'tem_permissao',return_value=True),patch.object(studio,'_resolver_caminho_criar',return_value=(loc,None)),patch.object(studio,'_localizar_nome_existente_criar',return_value=(None,None)),patch.object(studio,'categoria_usa_tiers',return_value=True),patch.object(studio,'get_db',return_value=conn),patch.object(studio,'_pedir_imagem',new=AsyncMock()) as prompt:
            run(studio._cmd_criar_carta(update,ctx))
        self.assertTrue(ctx.user_data['quick_auto'])
        self.assertEqual(ctx.user_data['tier_escolhido'],1)
        self.assertEqual(ctx.user_data['quick_tag_spec']['defaults'],['VirtualSinger'])
        prompt.assert_awaited_once_with(update,ctx,1)

    def test_transparent_overlay_is_valid_png(self):
        import base64,io
        from PIL import Image
        im=Image.open(io.BytesIO(base64.b64decode(weekly.TRANSPARENT.split(',')[1])))
        im.load();self.assertEqual(im.getpixel((0,0))[3],0)

    def test_latest_notice_only_new_scope_and_public_summary(self):
        release=next(r for r in reversed(__import__('json').loads((__import__('pathlib').Path('updates.json')).read_text(encoding='utf-8'))['releases']) if r.get('public_summary'))
        self.assertTrue(release['standalone']);self.assertTrue(release['preserve_previous'])
        self.assertIn('/mixar',release['public_article'])
        self.assertIn('/cancelarnegociacao',release['public_summary'])
        self.assertNotIn('0,1%',release['public_summary'])
        self.assertTrue(all(len(page)<750 for page in release['pages']))


class OwnershipTests(unittest.TestCase):
    def test_group_panel_rejects_other_user_and_allows_owner(self):
        query=NS(data='weekly|week|0|token',from_user=NS(id=2),answer=AsyncMock(),message=NS(chat=NS(id=-10,type='group'),message_id=50))
        update=NS(effective_user=query.from_user,callback_query=query)
        @contextmanager
        def fake():yield NS(execute=lambda *a:None,fetchone=lambda:(1,))
        with patch.object(guard,'tx',fake):
            with self.assertRaises(ApplicationHandlerStop):run(guard.guard(update,None))
            query.from_user.id=1;run(guard.guard(update,None))
        self.assertEqual(query.answer.await_count,1)

    def test_recipient_proposals_rely_on_recipient_validation(self):
        query=NS(data='btrade|accept|1',from_user=NS(id=2),message=NS())
        with patch.object(guard,'tx',side_effect=AssertionError('should use recipient handler')):
            run(guard.guard(NS(effective_user=query.from_user,callback_query=query),None))


if __name__=='__main__':unittest.main()
