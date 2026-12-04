"""Economia e fluxo da loja sem rede nem banco de produção."""
import os
from pathlib import Path
import re
import sqlite3
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ.update(BOT_TOKEN='123456:test-local-only',DATABASE_URL='postgresql://test:test@localhost/test',WEBHOOK_URL='https://example.invalid',SUPER_ADMIN_IDS='99')
import bot
from handlers import shop
from handlers.shop_rules import MIX_PRICE,SALE_PRICES,EVENT_SALE_PRICE,sale_value,sale_plan,SHOP_TEXTS,SHOP_VARS
from handlers.emoji_rules import BASIC_TIERS,resolve_roles


def run(coro):
    try:coro.send(None)
    except StopIteration as done:return done.value
    raise AssertionError('O teste tentou aguardar operação externa')


class Cursor:
    def __init__(self,db):self.db=db;self.cur=db.cursor()
    def execute(self,sql,params=()):
        if sql.startswith('SET LOCAL '):return
        if sql.startswith('SELECT pg_advisory_xact_lock'):return
        sql=sql.replace('::jsonb','')
        if 'FOR UPDATE' in sql and not self.db.in_transaction:self.db.execute('BEGIN')
        sql=sql.replace(' FOR UPDATE','').replace(' ILIKE ',' LIKE ').replace('=ANY(%s)',' IN (__list__)')
        chunks=re.split(r'(%s|__list__)',sql);out=[];values=[];index=0
        for chunk in chunks:
            if chunk in ('%s','__list__'):
                value=params[index];index+=1
                if chunk=='__list__':out.append(','.join('?' for _ in value) or 'NULL');values.extend(value)
                else:out.append('?');values.append(value)
            else:out.append(chunk)
        self.cur.execute(''.join(out),values)
    def fetchone(self):return self.cur.fetchone()
    def fetchall(self):return self.cur.fetchall()
    def close(self):self.cur.close()


class Connection:
    def __init__(self):
        self.db=sqlite3.connect(':memory:')
        self.db.create_function('clock_timestamp',0,lambda:__import__('datetime').datetime.now(__import__('datetime').timezone.utc).strftime('%Y-%m-%d %H:%M:%S'))
        self.db.create_function('ecco_usa_tiers',5,lambda cat,sub,ss,name,event:int(name!='Unit' and event is None))
        self.db.executescript("""
        CREATE TABLE negotiation_sessions(token TEXT PRIMARY KEY,kind TEXT,source INTEGER,destination INTEGER,status TEXT DEFAULT 'active',phase TEXT DEFAULT 'draft',expires TEXT DEFAULT (datetime('now','+15 minutes')));
        CREATE TABLE negotiation_participants(user_id INTEGER PRIMARY KEY,token TEXT);
        CREATE TABLE beta_events(version TEXT,user_id INTEGER,kind TEXT,details TEXT);
        CREATE TABLE transfer_receipts(operation TEXT PRIMARY KEY,user_id INTEGER,kind TEXT);
        CREATE TABLE beta_market(id INTEGER PRIMARY KEY,owner INTEGER,card INTEGER,quantity INTEGER,accepted TEXT,active BOOLEAN);
        CREATE TABLE usuarios(user_id INTEGER PRIMARY KEY,aqua_coins INTEGER,giros_restantes INTEGER);
        INSERT INTO usuarios VALUES(1,186,10),(2,50,3);
        CREATE TABLE categorias(id INTEGER PRIMARY KEY,nome TEXT);
        INSERT INTO categorias VALUES(1,'Música');
        CREATE TABLE subcategorias(id INTEGER PRIMARY KEY,nome TEXT);
        CREATE TABLE subsubcategorias(id INTEGER PRIMARY KEY,nome TEXT);
        CREATE TABLE eventos(id INTEGER PRIMARY KEY,nome TEXT);
        INSERT INTO eventos VALUES(1,'Natal');
        CREATE TABLE cartas(id INTEGER PRIMARY KEY,nome TEXT,tier INTEGER,event_id INTEGER,categoria_id INTEGER,subcategoria_id INTEGER,subsubcategoria_id INTEGER);
        INSERT INTO cartas VALUES(1,'Miku',1,NULL,1,NULL,NULL),(2,'Miku',5,NULL,1,NULL,NULL),(3,'Miku',6,NULL,1,NULL,NULL),(4,'Miku',1,1,1,NULL,NULL),(5,'Xiao',3,NULL,1,NULL,NULL),(6,'Unit',5,NULL,1,NULL,NULL);
        CREATE TABLE inventario(id INTEGER PRIMARY KEY,user_id INTEGER,carta_id INTEGER,quantidade INTEGER);
        INSERT INTO inventario VALUES(1,1,1,30),(2,1,2,5),(3,1,3,1),(4,1,4,1),(5,1,5,10),(6,1,6,10),(7,2,1,20);
        """)
    def cursor(self):return Cursor(self.db)
    def commit(self):self.db.commit()
    def rollback(self):self.db.rollback()
    def close(self):pass
    def wallet(self,uid=1):return self.db.execute('SELECT aqua_coins,giros_restantes FROM usuarios WHERE user_id=?',(uid,)).fetchone()
    def inventory(self):return self.db.execute('SELECT * FROM inventario ORDER BY id').fetchall()


class Message:
    def __init__(self,mid=100,text=None):self.message_id=mid;self.text=text;self.sent=[]
    async def reply_text(self,text=None,**kw):
        self.sent.append((text,kw));self.message_id+=1;return NS(message_id=self.message_id)


class Query:
    def __init__(self,data,mid,uid=1):self.data=data;self.from_user=NS(id=uid,username='test');self.message=Message(mid);self.answers=[];self.edits=[]
    async def answer(self,*args,**kw):self.answers.append((args,kw))
    async def edit_message_text(self,**kw):self.edits.append(kw);return self.message


class ShopTests(unittest.TestCase):
    def setUp(self):
        self.conn=Connection()
        def withdraw(cur,uid,cid,quantity):
            cur.execute('SELECT id,quantidade FROM inventario WHERE user_id=%s AND carta_id=%s ORDER BY id',(uid,cid));rows=cur.fetchall()
            if sum(r[1] for r in rows)<quantity:return False
            for ident,qty in rows:
                take=min(qty,quantity);cur.execute('UPDATE inventario SET quantidade=quantidade-%s WHERE id=%s',(take,ident));quantity-=take
                if not quantity:break
            return True
        self.withdraw=withdraw
        self.patches=[patch.object(shop,'get_db',return_value=self.conn),patch.object(shop,'_retirar_inventario',side_effect=withdraw,create=True),
            patch.object(shop,'obter_texto_publico',side_effect=lambda key:resolve_roles(SHOP_TEXTS[key],key,lambda k,d='':d,'basico'),create=True),
            patch.object(shop,'obter_emoji_tier',side_effect=lambda tier:BASIC_TIERS[tier],create=True),
            patch.object(shop,'obter_versao_textos_publicos',return_value='basico',create=True),patch.object(shop,'verificar_usuario',create=True)]
        for p in self.patches:p.start()
        self.ctx=NS(user_data={'shop':{'token':'abcdef','uid':1,'chat':7,'stage':'menu'}})
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.conn.db.close()
    def callback(self,action,uid=1,token='abcdef',chat=7):
        q=Query('loja|'+token+'|'+action,self.ctx.user_data['shop'].get('message',100),uid)
        run(shop.callback_loja(NS(callback_query=q,effective_chat=NS(id=chat)),self.ctx));return q
    def test_prices_and_unitary_event_precedence(self):
        self.assertEqual(MIX_PRICE,60);self.assertEqual(SALE_PRICES,{1:2,2:3,3:6,4:12,5:20,6:1200})
        self.assertEqual(sale_value(6,1),120);self.assertEqual(sale_value(5,None,False),2)
    def test_plan_counts_versions_without_expanding_large_quantities(self):
        cards=shop._inventory(1,ids=[1,2]);cards[0]['quantity']=10**9
        plan,total=sale_plan(cards,10**9+2)
        self.assertEqual(len(plan),2);self.assertEqual(total,2*10**9+40)
    def test_sale_receives_tier_value_not_one_coin(self):
        plan,total=sale_plan(shop._inventory(1,ids=[2]),3)
        self.assertEqual(total,60)
        self.assertEqual(shop._sell(1,{'plan':plan}),246)
        self.assertEqual(self.conn.db.execute('SELECT quantidade FROM inventario WHERE carta_id=2 AND user_id=1').fetchone()[0],2)
        self.assertEqual(self.conn.wallet(2),(50,3))
    def test_stale_inventory_does_not_pay(self):
        plan,total=sale_plan(shop._inventory(1,ids=[2]),5)
        self.conn.db.execute('UPDATE inventario SET quantidade=1 WHERE carta_id=2 AND user_id=1');self.conn.commit()
        before=self.conn.inventory()
        self.assertIsNone(shop._sell(1,{'plan':plan}))
        self.assertEqual(self.conn.wallet(),(186,10));self.assertEqual(self.conn.inventory(),before)
    def test_failed_partial_sale_rolls_back_everything(self):
        plan,total=sale_plan(shop._inventory(1,ids=[1,2]),32);before=self.conn.inventory()
        with patch.object(shop,'_retirar_inventario',side_effect=lambda cur,uid,cid,q:self.withdraw(cur,uid,cid,q) if cid==1 else False):
            self.assertIsNone(shop._sell(1,{'plan':plan}))
        self.assertEqual(self.conn.inventory(),before);self.assertEqual(self.conn.wallet(),(186,10))
    def test_sale_revalidates_value_after_tier_changes(self):
        plan,total=sale_plan(shop._inventory(1,ids=[2]),3)
        self.conn.db.execute('UPDATE cartas SET tier=1 WHERE id=2');self.conn.commit()
        self.assertIsNone(shop._sell(1,{'plan':plan}));self.assertEqual(self.conn.wallet(),(186,10))
    def test_purchase_costs_exactly_sixty_per_mix(self):
        self.assertEqual(shop._buy(1,3),(6,13));self.assertEqual(self.conn.wallet(),(6,13))
        self.assertIsNone(shop._buy(1,1));self.assertEqual(self.conn.wallet(),(6,13))
    def test_buy_does_not_allow_negative_or_insufficient_balance(self):
        for q in (0,-1,4):self.assertIsNone(shop._buy(1,q))
        self.assertEqual(self.conn.wallet(),(186,10))
    def test_bulk_excludes_ss_and_events(self):
        self.ctx.user_data['shop']['anchor']=1
        self.callback('bulk')
        self.assertEqual(self.ctx.user_data['shop']['ids'],[1,2])
    def test_sale_needs_confirmation_and_cannot_repeat(self):
        self.ctx.user_data['shop']['anchor']=2
        self.callback('card|2');self.callback('qty|3')
        self.assertEqual(self.conn.wallet(),(186,10))
        token=self.ctx.user_data['shop']['quote']['token']
        self.callback('sellconfirm|'+token);self.callback('sellconfirm|'+token)
        self.assertEqual(self.conn.wallet(),(246,10))
        self.assertEqual(self.ctx.user_data['shop']['stage'],'result')
    def test_old_foreign_and_other_chat_buttons_do_nothing(self):
        for uid,token,chat in ((2,'abcdef',7),(1,'oldtoken',7),(1,'abcdef',8)):
            q=self.callback('buyqty|1',uid,token,chat)
            self.assertTrue(q.answers[0][1]['show_alert'])
        self.assertEqual(self.conn.wallet(),(186,10))
    def test_purchase_preview_rechecks_balance(self):
        self.callback('buy');self.callback('buyqty|3');token=self.ctx.user_data['shop']['quote']['token']
        self.conn.db.execute('UPDATE usuarios SET aqua_coins=0 WHERE user_id=1');self.conn.commit()
        self.callback('buyconfirm|'+token)
        self.assertEqual(self.conn.wallet(),(0,10))
    def test_names_group_versions_into_single_entry(self):
        msg=Message();run(shop._names(msg,self.ctx))
        buttons=msg.sent[-1][1]['reply_markup'].inline_keyboard
        names=[b.text for row in buttons for b in row]
        self.assertEqual(sum('Miku' in n for n in names),1)
    def test_search_by_id_and_custom_sale_quantity(self):
        self.ctx.user_data['shop']['stage']='search';msg=Message(text='2')
        update=NS(effective_message=msg,effective_user=NS(id=1),effective_chat=NS(id=7))
        self.assertTrue(run(shop.handler_loja_texto(update,self.ctx)))
        self.callback('sellcustom');msg.text='3'
        self.assertTrue(run(shop.handler_loja_texto(update,self.ctx)))
        self.assertEqual(self.ctx.user_data['shop']['quote']['total'],60)
        self.assertEqual(self.conn.wallet(),(186,10))
    def test_new_commands_stop_shop_text_capture(self):
        self.ctx.user_data['shop']['stage']='sellqty'
        run(shop.handler_loja_comando(NS(effective_message=NS(text='/perfil'),effective_chat=NS(id=7)),self.ctx))
        self.assertEqual(self.ctx.user_data['shop']['stage'],'menu')
    def test_all_shop_texts_are_editable(self):
        for key in SHOP_TEXTS:self.assertIn(key,bot.TEXTOS_META)
        self.assertIn('{recebido}',bot.TEXTOS_META['loja_vendido']['vars'])
    def test_menu_and_purchase_render_same_price(self):
        msg=Message();run(shop._home(msg,self.ctx))
        self.assertIn('1 mix = 60',msg.sent[-1][0]);self.assertNotIn('10 EccoCoins',msg.sent[-1][0])
        q=self.callback('buy');self.assertIn('60 EccoCoins',q.edits[-1]['text'])


if __name__=='__main__':unittest.main()
