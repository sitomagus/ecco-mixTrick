"""Verificações sem token, Telegram, rede ou banco de produção.

SQLite executa os DELETEs e FKs; o adaptador só traduz parâmetros e os comandos
específicos do PostgreSQL. A ordem do bloqueio de cargos é conferida separadamente.
"""
import ast
import html
from pathlib import Path
import re
import sqlite3
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handlers import account_reset as reset, admin_access as access, admin_studio as studio
from handlers.admin_guide import INFOADMIN_PAGES


class Stop(Exception):
    pass


class Button:
    def __init__(self, text, callback_data):
        self.text, self.callback_data = text, callback_data


class Markup:
    def __init__(self, rows):
        self.inline_keyboard = rows


class Message:
    def __init__(self, text=None, caption=None):
        self.text, self.caption, self.sent = text, caption, []

    async def reply_text(self, text, **kwargs):
        self.sent.append((text, kwargs))


class Query:
    def __init__(self, data, uid=1):
        self.data, self.from_user = data, NS(id=uid)
        self.answers, self.edits, self.message = [], [], Message()

    async def answer(self, *args, **kwargs):
        self.answers.append((args, kwargs))

    async def edit_message_text(self, text, **kwargs):
        self.edits.append((text, kwargs))

    async def edit_message_reply_markup(self, **kwargs):
        self.edits.append(kwargs)


def run(coro):
    # Todos os awaits deste teste são fakes imediatos: dispensa loop/rede.
    try:
        coro.send(None)
    except StopIteration as done:
        return done.value
    raise AssertionError("O teste suspendeu uma operação externa")


def update(text=None, caption=None, data=None, uid=1):
    q = Query(data, uid) if data else None
    return NS(effective_user=NS(id=uid), effective_message=Message(text, caption), callback_query=q)


class AccessTests(unittest.TestCase):
    def setUp(self):
        access.bind_namespace(dict(ApplicationHandlerStop=Stop, eh_editor=lambda uid: uid == 99,
                                   InlineKeyboardButton=Button, InlineKeyboardMarkup=Markup))
        studio.bind_namespace(dict(eh_editor=lambda uid: uid == 99,
                                  InlineKeyboardButton=Button, InlineKeyboardMarkup=Markup))

    def test_all_admin_commands_silent_for_ordinary_user(self):
        for name in [*access.ADMIN_COMMANDS, "addcarta-natal", "addcarta_natal"]:
            for caption in (False, True):
                with self.subTest(name=name, caption=caption):
                    u = update(**{("caption" if caption else "text"): f"/{name}@eccotrick_bot argumento"})
                    with self.assertRaises(Stop):
                        run(access.handler_admin_silencioso(u, NS()))
                    self.assertEqual(u.effective_message.sent, [])

    def test_public_commands_and_staff_continue(self):
        for name in ("start", "info", "catalogo", "carta", "mixar", "eventos", "cancelar"):
            run(access.handler_admin_silencioso(update('/'+name), NS()))
        run(access.handler_admin_silencioso(update('/criar', uid=99), NS()))

    def test_private_callbacks_silently_acknowledged(self):
        for prefix in access._ADMIN_CALLBACK_PREFIXES:
            u = update(data=prefix+'0')
            with self.assertRaises(Stop):
                run(access.handler_admin_silencioso(u, NS()))
            self.assertEqual(u.callback_query.answers, [((), {})])
            self.assertFalse(u.callback_query.message.sent)
        for action in access._EVENT_ADMIN_ACTIONS:
            with self.assertRaises(Stop):
                run(access.handler_admin_silencioso(update(data=f'evento|{action}|1'), NS()))
        run(access.handler_admin_silencioso(update(data='evento|abrir|1|1'), NS()))

    def test_console_covers_registered_commands(self):
        public = set('start ajuda comandos comados info apelido perfil casar divorciar meuid mixar girar catalogo cartas artista ranking top colecao col vitrine tag carta trocar doar wishlist loja eventos natalpresente pular cancelar cancel cancelarnegociacao'.split())
        registered = set()
        for name in ('bot.py', 'eventos.py'):
            tree = ast.parse(Path(name).read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'CommandHandler':
                    value = ast.literal_eval(node.args[0])
                    registered.update([value] if isinstance(value, str) else value)
        from handlers import beta_platform
        collector=NS(handlers=[],add_handler=lambda handler,**kwargs:collector.handlers.append(handler))
        beta_platform.register(collector,{})
        from telegram.ext import CommandHandler
        for handler in collector.handlers:
            if isinstance(handler,CommandHandler):registered.update(handler.commands)
        public.update('semanal lojasemanal sintoniza oferecer minhasofertas novidades'.split())
        self.assertEqual(registered-public, set(access.ADMIN_COMMANDS))
        all_text = ''.join(access._console_page(i)[0] for i in range((len(access.ADMIN_COMMANDS)+4)//4))
        self.assertTrue(all('/'+command in all_text for command in access.ADMIN_COMMANDS))

    def test_guide_short_and_navigation(self):
        for i, page in enumerate(INFOADMIN_PAGES):
            plain = html.unescape(re.sub('<[^>]+>', '', page))
            self.assertLessEqual(len(plain), 750)
            self.assertIn(f'Equipe {i+1}/{len(INFOADMIN_PAGES)}', page)
            markup = studio._infoadmin_markup(i)
            self.assertTrue(any(b.callback_data == 'console|0' for row in markup.inline_keyboard for b in row))
        u = update('/infoadmin', uid=99)
        run(studio.cmd_infoadmin(u, NS()))
        self.assertEqual(len(u.effective_message.sent), 1)

    def test_notification_preferences_preserved(self):
        import json
        releases = json.loads(Path('updates.json').read_text(encoding='utf-8'))['releases']
        self.assertIs(next(r for r in releases if r['id']=='2026-12-04-console-contas')['notify'], False)
        self.assertIs(releases[-1]['notify'],False)
        self.assertEqual(len({r['id'] for r in releases}), len(releases))


class Cursor:
    def __init__(self, conn):
        self.conn, self.cur, self.special = conn, conn.db.cursor(), None

    def execute(self, sql, params=()):
        self.conn.executed.append(sql)
        self.special = None
        if sql.startswith('LOCK TABLE'):
            self.conn.db.execute('BEGIN')
            return
        if sql.startswith('SELECT to_regclass'):
            self.special = self.conn.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", params).fetchone() or (None,)
            return
        if self.conn.fail_on and self.conn.fail_on in sql:
            raise RuntimeError('Falha simulada')
        sql = sql.replace('%s', '?').replace(' FOR UPDATE', '').replace('user_id::text', 'CAST(user_id AS TEXT)')
        self.cur.execute(sql, params)

    def fetchone(self):
        return self.special if self.special is not None else self.cur.fetchone()

    def fetchall(self):
        return self.cur.fetchall()

    def close(self):
        self.cur.close()


class Connection:
    def __init__(self):
        self.db = sqlite3.connect(':memory:')
        self.db.execute('PRAGMA foreign_keys=ON')
        self.executed, self.fail_on = [], None
        self.closed = False
        self.db.executescript("""
        CREATE TABLE admins(user_id INTEGER PRIMARY KEY);
        CREATE TABLE usuarios(user_id INTEGER PRIMARY KEY,apelido TEXT UNIQUE,username TEXT,aqua_coins INTEGER,giros_restantes INTEGER,casado_com INTEGER REFERENCES usuarios ON DELETE SET NULL);
        INSERT INTO usuarios VALUES(1,'teste','testuser',90,15,NULL),(2,'outra','other',50,10,1);
        CREATE TABLE cartas(id INTEGER PRIMARY KEY,nome TEXT);
        INSERT INTO cartas VALUES(1,'Miku');
        CREATE TABLE categorias(id INTEGER PRIMARY KEY,nome TEXT);
        INSERT INTO categorias VALUES(1,'Jogos');
        CREATE TABLE config_textos(chave TEXT PRIMARY KEY,valor TEXT);
        INSERT INTO config_textos VALUES('inicio','Texto da equipe');
        CREATE TABLE liberacoes_giro(chave TEXT PRIMARY KEY,liberado_por INTEGER,disponivel INTEGER);
        INSERT INTO liberacoes_giro VALUES('miku',1,1);
        CREATE TABLE banimentos(user_id INTEGER PRIMARY KEY,aplicado_por INTEGER);
        INSERT INTO banimentos VALUES(1,99),(3,1);
        CREATE TABLE inventario(user_id INTEGER REFERENCES usuarios,carta_id INTEGER REFERENCES cartas,quantidade INTEGER);
        INSERT INTO inventario VALUES(1,1,50),(2,1,3);
        CREATE TABLE trocas(remetente_id INTEGER,destinatario_id INTEGER);
        INSERT INTO trocas VALUES(1,2),(2,3);
        CREATE TABLE evento_presentes(remetente_id INTEGER,destinatario_id INTEGER);
        INSERT INTO evento_presentes VALUES(1,2),(2,3);
        """)
        for table in ('wishlists','carta_curtidas','curtidas_wishlist_auto','conquistas_vitrine','conquistas_vitrine_mixes'):
            self.db.execute(f'CREATE TABLE {table}(user_id INTEGER REFERENCES usuarios ON DELETE CASCADE,carta_id INTEGER REFERENCES cartas)')
            self.db.executemany(f'INSERT INTO {table} VALUES(?,1)',[(1,),(2,)])
        for table in ('evento_giros_dados','evento_usuarios','admin_ultima_midia'):
            self.db.execute(f'CREATE TABLE {table}(user_id INTEGER)')
            self.db.executemany(f'INSERT INTO {table} VALUES(?)',[(1,),(2,)])
        for table, a, b in [('pedidos_casamento','proponente_id','destinatario_id'),('casamentos','usuario_a','usuario_b')]:
            self.db.execute(f'CREATE TABLE {table}({a} INTEGER REFERENCES usuarios ON DELETE CASCADE,{b} INTEGER REFERENCES usuarios ON DELETE CASCADE)')
            self.db.execute(f'INSERT INTO {table} VALUES(1,2)')
        self.db.commit()

    def cursor(self): return Cursor(self)
    def commit(self): self.db.commit()
    def rollback(self): self.db.rollback()
    def close(self): self.closed = True
    def rows(self, table): return self.db.execute(f'SELECT * FROM {table}').fetchall()


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.conn = Connection()
        reset.bind_namespace(dict(get_db=lambda:self.conn, SUPER_ADMINS=[99], ApplicationHandlerStop=Stop,
                                  InlineKeyboardButton=Button, InlineKeyboardMarkup=Markup, esc=html.escape))

    def tearDown(self): self.conn.db.close()

    def test_delete_personal_data_preserve_contributions_and_other_user(self):
        self.assertEqual(reset._delete_account(1), 'deleted')
        self.assertEqual(self.conn.rows('usuarios'),[(2,'outra','other',50,10,None)])
        self.assertEqual(self.conn.rows('inventario'),[(2,1,3)])
        for table in ('wishlists','carta_curtidas','curtidas_wishlist_auto','conquistas_vitrine','conquistas_vitrine_mixes'):
            self.assertEqual(self.conn.rows(table),[(2,1)])
        for table in ('evento_usuarios','evento_giros_dados','admin_ultima_midia'):
            self.assertEqual(self.conn.rows(table),[(2,)])
        self.assertEqual(self.conn.rows('casamentos'),[])
        self.assertEqual(self.conn.rows('pedidos_casamento'),[])
        self.assertEqual(self.conn.rows('trocas'),[(2,3)])
        self.assertEqual(self.conn.rows('evento_presentes'),[(2,3)])
        self.assertEqual(self.conn.rows('cartas'),[(1,'Miku')])
        self.assertEqual(self.conn.rows('categorias'),[(1,'Jogos')])
        self.assertEqual(self.conn.rows('config_textos'),[('inicio','Texto da equipe')])
        self.assertEqual(self.conn.rows('liberacoes_giro'),[('miku',None,1)])
        self.assertEqual(self.conn.rows('banimentos'),[(3,0)])
        self.conn.db.execute("INSERT INTO usuarios(user_id,apelido) VALUES(4,'teste')")
        self.assertTrue(self.conn.closed)
        self.assertEqual(self.conn.executed[0], 'LOCK TABLE admins IN SHARE ROW EXCLUSIVE MODE')

    def test_staff_and_superadmin_protected(self):
        self.conn.db.execute('INSERT INTO admins VALUES(1)'); self.conn.db.commit()
        before = self.conn.rows('inventario')
        self.assertEqual(reset._delete_account(1),'protected')
        self.assertEqual(reset._delete_account(99),'protected')
        self.assertEqual(self.conn.rows('inventario'),before)
        self.assertEqual(len(self.conn.rows('usuarios')),2)

    def test_missing_and_sql_failure_rollback(self):
        self.assertEqual(reset._delete_account(500),'missing')
        self.conn.fail_on = 'DELETE FROM evento_presentes'
        with self.assertRaises(RuntimeError): reset._delete_account(1)
        self.assertEqual(self.conn.rows('inventario'),[(1,1,50),(2,1,3)])
        self.assertEqual(self.conn.rows('usuarios')[1][-1],1)

    def test_expired_or_forged_confirmation_never_deletes(self):
        for pending, token in [(None,'bad'),({'uid':1,'token':'right','expires':0},'right'),({'uid':1,'token':'right','expires':10**20},'bad')]:
            context=NS(user_data={'conta_reset_pending':pending})
            with patch.object(reset,'_delete_account') as delete:
                run(reset.callback_conta_reset(update(data='conta_reset|confirm|'+token,uid=99),context))
                delete.assert_not_called()

    def test_confirm_rechecks_staff_after_preview(self):
        context=NS(user_data={},application=NS())
        run(reset._preview(Message(),context,1))
        token=context.user_data['conta_reset_pending']['token']
        self.conn.db.execute('INSERT INTO admins VALUES(1)');self.conn.db.commit()
        with self.assertRaises(Stop):
            run(reset.callback_conta_reset(update(data='conta_reset|confirm|'+token,uid=99),context))
        self.assertEqual(len(self.conn.rows('usuarios')),2)

    def test_sessions_and_drafts_cleared_without_erasing_other_sessions(self):
        class Conversation:
            per_user, per_chat = True, True
            def __init__(self): self._conversations={(10,1):5,(10,2):6}
        conversation=Conversation()
        app=NS(user_data={1:{'cadastro':'old'},2:{'bio_edit':True,'doarui':{'target_id':1}},3:{'tradeui':{'target_id':2}}},handlers={0:[conversation]})
        app.drop_user_data=lambda uid:app.user_data.pop(uid,None)
        reset.bind_namespace(dict(ConversationHandler=Conversation))
        reset._clear_account_sessions(app,1)
        self.assertNotIn(1,app.user_data)
        self.assertEqual(app.user_data[2],{'bio_edit':True})
        self.assertEqual(app.user_data[3],{'tradeui':{'target_id':2}})
        self.assertEqual(conversation._conversations,{(10,2):6})

    def test_non_superadmin_cannot_open_or_confirm(self):
        for action in ('start','pick|1','confirm|token'):
            u=update(data='conta_reset|'+action,uid=2)
            run(reset.callback_conta_reset(u,NS(user_data={})))
            self.assertFalse(u.callback_query.message.sent)
        self.assertEqual(len(self.conn.rows('usuarios')),2)

    def test_search_by_alias_username_id_and_cancel(self):
        for text in ('teste','@testuser','1'):
            ctx=NS(user_data={'conta_reset_search':True})
            with self.assertRaises(Stop):
                run(reset.handler_conta_reset_busca(update(text,uid=99),ctx))
            self.assertEqual(ctx.user_data['conta_reset_pending']['uid'],1)
        ctx=NS(user_data={'conta_reset_search':True})
        with self.assertRaises(Stop):run(reset.handler_conta_reset_busca(update('/cancelar',uid=99),ctx))
        self.assertFalse(ctx.user_data)


if __name__ == '__main__': unittest.main()
