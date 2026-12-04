"""Avisos datados, revisões sem duplicação e remoção de mensagens rastreadas."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from handlers import admin_updates as notices


def run(coro):
    try:coro.send(None)
    except StopIteration as result:return result.value
    raise AssertionError('O teste tentou aguardar operação externa')


class UpdateTests(unittest.TestCase):
    def test_standalone_notice_has_only_its_own_pages(self):
        releases=[{'id':'2026-12-03-old','pages':['Aviso anterior']},
                  {'id':'2026-12-04-music','standalone':True,'pages':['Música','Ativação']}]
        with patch.object(notices,'_releases',return_value=releases):
            text,_=notices._page(releases[-1],1)
        self.assertIn('Ativação',text);self.assertIn('2/2',text);self.assertNotIn('Aviso anterior',text)

    def test_preserve_previous_records_new_notice_without_deleting(self):
        statements=[]
        class Cursor:
            def execute(self,sql,params=()):statements.append(sql)
            def fetchall(self):return [(10,)]
            def close(self):pass
        conn=NS(cursor=lambda:Cursor(),commit=lambda:None,close=lambda:None)
        class Bot:
            async def delete_message(self,**kw):raise AssertionError('Não deve apagar o aviso anterior')
        with patch.object(notices,'get_db',return_value=conn,create=True):
            run(notices._store_and_remove(Bot(),1,{'id':'2026-12-04-music','preserve_previous':True},12))
        self.assertTrue(any('INSERT INTO' in sql for sql in statements))
        self.assertFalse(any('SET message_id=NULL' in sql for sql in statements))

    def test_every_page_has_its_release_date(self):
        releases=[{'id':'2026-12-03-antiga','pages':['Antiga'],'date':'2026-12-03'},
                  {'id':'2026-12-04-nova','pages':['Nova','Mais'],'date':'2026-12-04'}]
        with patch.object(notices,'_releases',return_value=releases):
            for i,day in enumerate(('04/12/2026','04/12/2026','03/12/2026')):
                text,_=notices._page(releases[-1],i)
                self.assertTrue(text.startswith(f'🫧 <b>Atualização do dia · {day}</b>\n📖 Guia da equipe: /admininfo\n\n'))

    def test_revision_replaces_old_content_without_breaking_old_callbacks(self):
        releases=[{'id':'2026-12-03-a','pages':['Histórico']},
                  {'id':'2026-12-04-b','pages':['Texto antigo']},
                  {'id':'2026-12-04-c','pages':['Texto refeito'],'supersedes':['2026-12-04-b']}]
        with patch.object(notices,'_releases',return_value=releases):
            latest=notices._page(releases[-1],0)[0]
            previous=notices._page(releases[-1],1)[0]
            self.assertIn('Texto refeito',latest)
            self.assertIn('Histórico',previous)
            self.assertNotIn('Texto antigo',latest+previous)
            self.assertIn('Texto antigo',notices._page(releases[1],0)[0])
            self.assertIn('1/2',latest)

    def test_actual_release_is_dated_short_and_has_new_id(self):
        releases=notices._releases();release=next(r for r in releases if r['id']=='2026-12-04-aviso-guia-v3')
        self.assertEqual(release['date'],'2026-12-04')
        self.assertEqual(release['supersedes'],['2026-12-04-aviso-dia-v2'])
        self.assertEqual(len(release['pages']),6)
        for i in range(6):
            text,_=notices._page(release,i)
            self.assertIn('Atualização do dia · 04/12/2026',text)
            self.assertIn('📖 Guia da equipe: /admininfo',text)
            self.assertLessEqual(len(text),750)

    def test_new_same_day_notice_recorded_before_previous_messages_deleted(self):
        events=[]
        class Cursor:
            def execute(self,sql,params=()):events.append(('sql',sql,params))
            def fetchall(self):return [(10,),(11,),(10,)]
            def close(self):pass
        conn=NS(cursor=lambda:Cursor(),commit=lambda:events.append(('commit',)),close=lambda:None)
        class Bot:
            async def delete_message(self,**kw):events.append(('delete',kw['message_id']))
        notices.bind_namespace({'get_db':lambda:conn})
        run(notices._store_and_remove(Bot(),1,{'id':'2026-12-04-nova'},12))
        self.assertEqual([e for e in events if e[0]=='delete'],[('delete',10),('delete',11)])
        insert=next(i for i,e in enumerate(events) if e[0]=='sql' and 'INSERT INTO' in e[1])
        first_delete=next(i for i,e in enumerate(events) if e[0]=='delete')
        self.assertLess(insert,first_delete)
        self.assertTrue(any(e[0]=='commit' for e in events[insert:first_delete]))

    def test_failed_deletion_keeps_record_for_future_retry(self):
        statements=[]
        class Cursor:
            def execute(self,sql,params=()):statements.append(sql)
            def fetchall(self):return [(10,)]
            def close(self):pass
        conn=NS(cursor=lambda:Cursor(),commit=lambda:None,close=lambda:None)
        class Bot:
            async def delete_message(self,**kw):raise RuntimeError('Telegram recusou')
        notices.bind_namespace({'get_db':lambda:conn})
        with self.assertLogs(level='WARNING'):
            run(notices._store_and_remove(Bot(),1,{'id':'2026-12-04-nova'},12))
        self.assertFalse(any('SET message_id=NULL' in sql for sql in statements))


if __name__=='__main__':unittest.main()
