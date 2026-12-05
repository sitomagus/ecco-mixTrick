"""Regras de tags, editor com mídia, menus e botões; sem banco/Telegram reais."""
import ast
import copy
import html
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch, AsyncMock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ.update(BOT_TOKEN='123456:test-local-only',DATABASE_URL='postgresql://test:test@localhost/test',WEBHOOK_URL='https://example.invalid',SUPER_ADMIN_IDS='99')
from telegram import InlineKeyboardMarkup
from telegram.error import BadRequest
from handlers import tag_rules as tags, editor_media, emoji_rules, public_menu, card_search


def run(coro):
    try:coro.send(None)
    except StopIteration as result:return result.value
    raise AssertionError('Teste suspendeu operação externa')


class TagCursor:
    def __init__(self,db):self.db=db;self.cur=db.cursor()
    def execute(self,sql,params=()):
        if 'pg_advisory_xact_lock' in sql:return
        sql=sql.replace('%s','?').replace(' FOR UPDATE','').replace("'{}'","'[]'")
        params=tuple(json.dumps(p) if isinstance(p,list) else p for p in params)
        self.cur.execute(sql,params)
    def _decode(self,row):
        if row is None:return None
        return tuple(json.loads(v) if d[0] in ('tags','tags_adicionais','tags_removidas') else v for d,v in zip(self.cur.description,row))
    def fetchone(self):return self._decode(self.cur.fetchone())
    def fetchall(self):return [self._decode(r) for r in self.cur.fetchall()]


class TagsTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.executescript("""
        CREATE TABLE nome_tags_padrao(nome TEXT PRIMARY KEY,tags TEXT);
        CREATE TABLE cartas(id INTEGER PRIMARY KEY,nome TEXT,tags_personalizadas BOOLEAN DEFAULT FALSE,tags_adicionais TEXT DEFAULT '[]',tags_removidas TEXT DEFAULT '[]');
        CREATE TABLE tags(id INTEGER PRIMARY KEY AUTOINCREMENT,nome TEXT UNIQUE);
        CREATE TABLE carta_tags(carta_id INTEGER,tag_id INTEGER,PRIMARY KEY(carta_id,tag_id));
        INSERT INTO cartas(id,nome) VALUES(699,'Miku'),(700,'Miku'),(701,'Xiao');
        """)
        self.cur=TagCursor(self.db)
        tags.set_defaults(self.cur,'Miku',['VirtualSinger'])
        self.db.commit()
    def tearDown(self):self.db.close()
    def values(self,cid):
        return {r[0] for r in self.db.execute('SELECT t.nome FROM tags t JOIN carta_tags ct ON t.id=ct.tag_id WHERE ct.carta_id=?',(cid,))}
    def test_caption_defaults_and_extras_do_not_carry(self):
        tags.apply_caption_tags(self.cur,'Miku',699,tags.parse_caption_tags('#VirtualSinger + #LeoNeed'))
        tags.apply_caption_tags(self.cur,'Miku',700,tags.parse_caption_tags(''))
        self.assertEqual(self.values(699),{'VirtualSinger','LeoNeed'})
        self.assertEqual(self.values(700),{'VirtualSinger'})
    def test_only_plus_uses_existing_defaults(self):
        tags.apply_caption_tags(self.cur,'Miku',699,tags.parse_caption_tags('+ #LeoNeed'))
        self.assertEqual(self.values(699),{'VirtualSinger','LeoNeed'})
    def test_plain_hashtags_change_defaults_all_linked_versions(self):
        tags.apply_caption_tags(self.cur,'Miku',699,tags.parse_caption_tags('#Singer'))
        self.assertEqual(self.values(699),{'Singer'})
        self.assertEqual(self.values(700),{'Singer'})
    def test_future_default_changes_preserve_extras_and_exclusions(self):
        tags.change_card_tags(self.cur,[699],['LeoNeed'],'adicionar')
        tags.change_card_tags(self.cur,[699],['VirtualSinger'],'remover')
        tags.set_defaults(self.cur,'Miku',['VirtualSinger','Vocaloid'])
        self.assertEqual(self.values(699),{'LeoNeed','Vocaloid'})
        self.assertEqual(self.values(700),{'VirtualSinger','Vocaloid'})
    def test_define_is_independent_and_restore_relinks(self):
        tags.change_card_tags(self.cur,[699],['Nightcord'],'definir')
        tags.set_defaults(self.cur,'Miku',['Vocaloid'])
        self.assertEqual(self.values(699),{'Nightcord'})
        tags.restore_card(self.cur,699)
        self.assertEqual(self.values(699),{'Vocaloid'})
        tags.set_defaults(self.cur,'Miku',['Singer'])
        self.assertEqual(self.values(699),{'Singer'})
    def test_legacy_custom_lists_preserved(self):
        tags.write_card_tags(self.cur,699,['Legacy'],True)
        tags.set_defaults(self.cur,'Miku',['New'])
        self.assertEqual(self.values(699),{'Legacy'})
    def test_batch_limit_failure_can_rollback_everything(self):
        tags.change_card_tags(self.cur,[700],['One','Two'],'adicionar');self.db.commit()
        before=self.values(699),self.values(700)
        with self.assertRaises(ValueError):
            try:tags.change_card_tags(self.cur,[699,700],['Three'],'adicionar')
            except ValueError:self.db.rollback();raise
        self.assertEqual((self.values(699),self.values(700)),before)
    def test_default_limit_failure_can_rollback_everything(self):
        tags.change_card_tags(self.cur,[699],['One','Two'],'adicionar');self.db.commit()
        with self.assertRaises(ValueError):
            try:tags.set_defaults(self.cur,'Miku',['VirtualSinger','Three'])
            except ValueError:self.db.rollback();raise
        self.assertEqual(tags.default_tags(self.cur,'Miku'),['VirtualSinger'])
        self.assertEqual(self.values(700),{'VirtualSinger'})
    def test_names_batch_and_case_insensitive_duplicates(self):
        tags.change_defaults(self.cur,['Xiao','Miku'],['Liyue'],'adicionar')
        self.assertIn('Liyue',self.values(701))
        self.assertEqual(tags.parse_tags('#UG #ug'),['ug'])
    def test_missing_id_rolls_back_batch(self):
        with self.assertRaises(ValueError):
            try:tags.change_card_tags(self.cur,[699,999],['Tag'],'adicionar')
            except ValueError:self.db.rollback();raise
        self.assertEqual(self.values(699),{'VirtualSinger'})
    def test_invalid_caption_and_combined_limit(self):
        for caption in ('#A +','#A + #B + #C','#A #B + #C #D'):
            with self.assertRaises(ValueError):tags.parse_caption_tags(caption)
        self.assertEqual(tags.parse_caption_tags('imagem 1+2'),{'defaults':None,'extras':[]})


class FakeMessage:
    def __init__(self,kind=None):self.photo=kind=='photo';self.animation=kind=='animation';self.calls=[]
    async def reply_text(self,text=None,**kwargs):
        if text is not None:kwargs['text']=text
        self.calls.append(('text',kwargs))
    async def reply_photo(self,**kwargs):self.calls.append(('photo',kwargs))
    async def reply_animation(self,**kwargs):self.calls.append(('animation',kwargs))


class FakeQuery:
    def __init__(self,kind):self.message=FakeMessage(kind);self.calls=[]
    async def edit_message_text(self,**kwargs):self.calls.append(('text',kwargs))
    async def edit_message_caption(self,**kwargs):self.calls.append(('caption',kwargs))
    async def edit_message_media(self,**kwargs):self.calls.append(('media',kwargs))
    async def edit_message_reply_markup(self,**kwargs):self.calls.append(('markup',kwargs))


class MediaMenuTests(unittest.TestCase):
    def test_editor_text_to_photo_and_gif(self):
        for kind in ('photo','animation'):
            q=FakeQuery(None)
            run(editor_media.show_card(q,{'file_id':'stored-id','media_type':kind},'Menu',None))
            self.assertEqual(q.message.calls[0][0],kind)
            self.assertEqual(q.message.calls[0][1]['caption'],'Menu')
    def test_editor_existing_media_edits_same_message(self):
        q=FakeQuery('photo')
        run(editor_media.show_card(q,{'file_id':'updated-id','media_type':'photo'},'Menu',None))
        self.assertEqual(q.calls[0][0],'media')
        self.assertEqual(q.calls[0][1]['media'].media,'updated-id')
    def test_editor_submenus_work_as_caption(self):
        q=FakeQuery('animation')
        run(editor_media.edit_panel(q,'Submenu',parse_mode='HTML'))
        self.assertEqual(q.calls,[('caption',{'caption':'Submenu','parse_mode':'HTML'})])
    def test_premium_button_falls_back_to_correct_tier_colour(self):
        button=emoji_rules.tier_button('Miku',2,'ed_pick|699','<tg-emoji emoji-id="123">👤</tg-emoji>','premium')
        self.assertEqual(button.to_dict()['icon_custom_emoji_id'],'123')
        calls=[]
        async def send(**kw):
            calls.append(kw)
            if len(calls)==1:raise BadRequest('CUSTOM_EMOJI_INVALID')
        run(emoji_rules.send_with_emoji_fallback(send,text='lista',reply_markup=InlineKeyboardMarkup([[button]])))
        fallback=calls[-1]['reply_markup'].inline_keyboard[0][0]
        self.assertEqual(fallback.text,'🩷 Miku T2')
        self.assertNotIn('icon_custom_emoji_id',fallback.to_dict())
    def test_leaving_media_editor_returns_text_dashboard(self):
        q=FakeQuery('photo')
        run(editor_media.leave_panel(q,'Studio',reply_markup=None))
        self.assertEqual(q.calls,[('markup',{'reply_markup':None})])
        self.assertEqual(q.message.calls,[('text',{'text':'Studio','reply_markup':None})])
    def test_public_command_deduplication_aliases_and_seasonal_hidden(self):
        saved='• /girar — Mixar\n• /mixar — Duplicado\n• /pular — Pular\n• /natalpresente — Natal\n• /meuid — ID'
        texts=[public_menu.command_page(saved,i)[0] for i in range(len(public_menu.SECTIONS))]
        text='\n'.join(texts)
        self.assertEqual(text.count('<code>/mixar</code>'),1)
        for command in ('pular','natalpresente','meuid','girar'):
            self.assertNotRegex(text,r'/'+command+r'\b')
        self.assertTrue(texts[0].index('/mixar')<texts[0].index('/colecao'))
    def test_tier_suffix_query(self):
        for suffix in ('T2','tier 2','t 2'):
            self.assertEqual(card_search.parse_card_query('Kagamine Len '+suffix),('Kagamine Len',2))
        for suffix in ('SS+','ss','T6'):
            self.assertEqual(card_search.parse_card_query('Miku '+suffix),('Miku',6))
        self.assertEqual(card_search.parse_card_query('Tier 2 de um jogo'),('Tier 2 de um jogo',None))
    def test_manual_emoji_override_does_not_change_global_pattern(self):
        cfg={'emoji_padrao_mix':'🎧'}
        getter=lambda key,default='':cfg.get(key,default)
        self.assertEqual(emoji_rules.resolve_roles('🎲 Mix','giro_multi',getter,'premium'), '🎧 Mix')
        self.assertEqual(emoji_rules.resolve_roles('💿 Mix','giro_multi',getter,'premium',False),'💿 Mix')
        self.assertEqual(emoji_rules.resolve_roles('{emoji_mix} Mix','giro_multi',getter,'premium',False),'🎧 Mix')
        self.assertEqual(emoji_rules.resolve_roles('🎲 Mix','giro_multi',getter,'basico'),'🎲 Mix')
    def test_update_pages_grouped_short_valid_html(self):
        import xml.etree.ElementTree as ET
        release=json.loads(Path('updates.json').read_text(encoding='utf-8'))['releases'][-1]
        self.assertFalse(release['notify'])
        for page in release['pages']:
            ET.fromstring('<root>'+page+'</root>')
            self.assertLessEqual(len(re.sub('<[^>]+>','',page)),750)


class EditorFlowTests(unittest.TestCase):
    def test_initial_editor_and_search_show_lists_without_selected_card(self):
        import bot
        from handlers import card_studio as studio
        message=FakeMessage()
        update=NS(effective_user=NS(id=99),effective_message=message,message=NS(text='Miku',**message.__dict__),callback_query=None)
        update.message=message;message.text='Miku'
        context=NS(user_data={},args=[])
        with patch.object(studio,'tem_permissao',return_value=True),patch.object(studio,'_montar_lista_selecao_edicao',return_value=('Lista',None)),patch.object(studio,'_montar_resultados_edicao',return_value=('Busca',None)):
            self.assertEqual(run(studio.ed_start(update,context)),bot.ED_MENU)
            self.assertEqual(run(studio.ed_receber_id_texto(update,context)),bot.ED_MENU)
        self.assertEqual([c[0] for c in message.calls],['text','text'])
    def test_selecting_editor_card_loads_its_media(self):
        import bot
        from handlers import card_studio as studio
        q=FakeQuery(None);q.data='ed_pick|699';q.from_user=NS(id=99)
        async def answer(*a,**kw):pass
        q.answer=answer
        d={'id':699,'file_id':'saved-photo','media_type':'photo'}
        with patch.object(studio,'_carregar_carta_dict',return_value=d),patch.object(studio,'_montar_menu_edicao',return_value=('Dados',None)):
            state=run(studio.ed_menu_callback(NS(callback_query=q),NS(user_data={'admin_id':99})))
        self.assertEqual(state,bot.ED_MENU)
        self.assertEqual(q.message.calls[0][0],'photo')
        self.assertEqual(q.message.calls[0][1]['photo'],'saved-photo')

    def test_card_search_filters_tier_and_opens_single_result(self):
        import bot
        from handlers import economy
        class Cursor:
            def execute(self,sql,params):self.params=params;self.sql=sql
            def fetchall(self):return [(699,'Kagamine Len',2,None)]
            def close(self):pass
        cur=Cursor();conn=NS(cursor=lambda:cur,close=lambda:None)
        msg=FakeMessage();u=NS(effective_user=NS(id=1,username='user'),effective_message=msg)
        with patch.object(economy,'get_db',return_value=conn),patch.object(economy,'verificar_usuario'),patch.object(economy,'_enviar_carta_por_id',new_callable=AsyncMock) as send:
            run(economy.cmd_carta(u,NS(args=['Kagamine','Len','T2'],bot='fakebot')))
            send.assert_awaited_once_with(msg,1,699,'fakebot')
        self.assertEqual(cur.params,('%Kagamine Len%',2))
        self.assertIn('c.event_id IS NULL',cur.sql)

    def test_main_handler_registration_without_network_or_database(self):
        import bot
        tree=ast.parse(Path('bot.py').read_text(encoding='utf-8'))
        main=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='main')
        stop=next(i for i,n in enumerate(main.body) if isinstance(n,ast.AsyncFunctionDef) and n.name=='handle_webhook')
        main=copy.deepcopy(main);main.name='registration_only';main.body=main.body[:stop]+[ast.Return(ast.Name('app',ast.Load()))]
        module=ast.fix_missing_locations(ast.Module(body=[main],type_ignores=[]))
        ns=dict(bot.__dict__);ns['print']=lambda *a,**k:None;exec(compile(module,'registration_only','exec'),ns)
        application=run(ns['registration_only']())
        self.assertIn(-100,application.handlers)
        self.assertIn(-3,application.handlers)
        self.assertTrue(any(getattr(h,'commands',None)==frozenset({'setaremoji'}) for h in application.handlers[0]))


if __name__=='__main__':unittest.main()
