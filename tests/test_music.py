"""Históricos, OAuth e isolamento musical; sem contas ou banco de produção."""
import asyncio
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from music import core, runtime
from music.data import importar, periodo
from telegram.ext import ApplicationHandlerStop


class Context:
    async def __aenter__(self):
        return self
    async def __aexit__(self, *args):
        return False


class Connection(Context):
    def __init__(self, uid=None, token=None):
        self.uid, self.token = uid, token
        self.executed = []
    def transaction(self):
        return Context()
    async def fetchval(self, sql, *args):
        self.executed.append((sql, args))
        return self.uid if 'RETURNING id' in sql else self.token
    async def execute(self, sql, *args):
        self.executed.append((sql, args))


class Pool:
    def __init__(self, connection):
        self.connection = connection
    def acquire(self):
        return self.connection


class ImportTests(unittest.TestCase):
    def test_previous_month_and_timezone(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        a,b=periodo('',datetime(2026,1,4,tzinfo=ZoneInfo('America/Sao_Paulo')))
        self.assertEqual((a.year,a.month,b.year,b.month),(2025,12,2026,1))
        self.assertEqual(a.utcoffset().total_seconds(),-10800)

    def test_month_boundary_and_real_minutes(self):
        a,b=periodo('2026-11')
        rows=[{'ts':stamp,'master_metadata_album_artist_name':'Artist','master_metadata_track_name':'Song','ms_played':60000}
              for stamp in ['2026-11-01T02:59:59Z','2026-11-01T03:00:00Z','2026-12-01T02:59:59Z','2026-12-01T03:00:00Z']]
        card=importar(json.dumps(rows).encode(),a,b).card(a,'apelido',True)
        self.assertEqual((card['minutos'],card['scrobbles']),(2,2))

    def test_zip_legacy_format_and_casefold(self):
        a,b=periodo('2026-11');blob=io.BytesIO()
        with zipfile.ZipFile(blob,'w') as z:
            z.writestr('nested/StreamingHistory_music0.json',json.dumps([
                {'endTime':'2026-11-05 12:00','artistName':'aespa','trackName':'Whiplash','msPlayed':90000},
                {'endTime':'2026-11-05 12:01','artistName':'AESPA','trackName':'whiplash','msPlayed':90000}]))
            z.writestr('secret.txt','not a history')
        card=importar(blob.getvalue(),a,b).card(a,'x',True)
        self.assertEqual(card['artistas'],['aespa']);self.assertEqual(card['minutos'],3)

    def test_invalid_inputs_and_empty_month(self):
        a,b=periodo('2026-11')
        for text in ['2026-13','novembro','2099-01']:
            with self.assertRaises(ValueError):periodo(text)
        with self.assertRaises(ValueError):importar(b'{}',a,b)
        with self.assertRaises(ValueError):importar(b'[]',a,b).card(a,'x',True)

    def test_rejects_boolean_duration(self):
        a,b=periodo('2026-11')
        rows=[dict(ts='2026-11-05T12:00:00Z',master_metadata_album_artist_name='a',master_metadata_track_name='b',ms_played=True)]
        with self.assertRaises(ValueError):importar(json.dumps(rows).encode(),a,b).card(a,'x',True)


class MusicTests(unittest.IsolatedAsyncioTestCase):
    async def test_oauth_expired_state_never_exchanges_code(self):
        conn=Connection()
        with patch.object(core,'db',Pool(conn)),patch.object(core,'tokens',AsyncMock()) as exchange:
            response=await core.callback(NS(query={'state':'expired','code':'code'}))
        self.assertEqual(response.status,400);exchange.assert_not_awaited()
        self.assertNotEqual(conn.executed[0][1][0],'expired')

    async def test_oauth_saves_encrypted_refresh_for_bound_user(self):
        conn=Connection(uid=42)
        with patch.dict(os.environ,SPOTIFY_CLIENT_SECRET='local-test-secret',WEBHOOK_URL='https://example.invalid'),patch.object(core,'db',Pool(conn)),patch.object(core,'tokens',AsyncMock(return_value={'refresh_token':'private-refresh'})):
            response=await core.callback(NS(query={'state':'personal-link','code':'code'}))
            sql,args=conn.executed[-1]
            self.assertEqual(args[0],42);self.assertNotIn('private-refresh',args[1])
            self.assertEqual(core.token_cipher().decrypt(args[1].encode()).decode(),'private-refresh')
        self.assertEqual(response.status,200)

    async def test_oauth_cancellation_does_not_save_tokens(self):
        conn=Connection(uid=42)
        with patch.object(core,'db',Pool(conn)),patch.object(core,'tokens',AsyncMock()) as exchange:
            response=await core.callback(NS(query={'state':'state','error':'access_denied'}))
        self.assertEqual(response.status,200);exchange.assert_not_awaited();self.assertEqual(len(conn.executed),1)

    async def test_refresh_rotates_encrypted_token(self):
        with patch.dict(os.environ,SPOTIFY_CLIENT_SECRET='local-test-secret'):
            conn=Connection(token=core.token_cipher().encrypt(b'old').decode())
            with patch.object(core,'db',Pool(conn)),patch.object(core,'tokens',AsyncMock(return_value={'access_token':'access','refresh_token':'new'})):
                self.assertEqual(await core.acesso(42),'access')
                self.assertEqual(core.token_cipher().decrypt(conn.executed[-1][1][1].encode()),b'new')

    async def test_delete_confirmation_is_owner_bound(self):
        q=NS(data='music_delete|42|token',from_user=NS(id=7),answer=AsyncMock(),edit_message_text=AsyncMock())
        with patch.object(core,'db',NS(execute=AsyncMock())) as db:
            with self.assertRaises(ApplicationHandlerStop):await runtime.delete_callback(NS(callback_query=q),NS(user_data={}))
        db.execute.assert_not_awaited();q.edit_message_text.assert_not_awaited()

    async def test_delete_only_removes_musical_profile(self):
        q=NS(data='music_delete|42|token',from_user=NS(id=42),answer=AsyncMock(),edit_message_text=AsyncMock())
        ctx=NS(user_data={'music_delete':('token',float('inf'))})
        with patch.object(runtime,'_ready',True),patch.object(core,'db',NS(execute=AsyncMock())) as db:
            with self.assertRaises(ApplicationHandlerStop):await runtime.delete_callback(NS(callback_query=q),ctx)
        db.execute.assert_awaited_once_with('DELETE FROM ecco_music_perfis WHERE id=$1',42)
        self.assertNotIn('music_delete',ctx.user_data)

    async def test_delete_expiration_and_cancel_preserve_data(self):
        db=NS(execute=AsyncMock())
        with patch.object(core,'db',db):
            for command in ['music_delete|42|token','music_cancel|42']:
                q=NS(data=command,from_user=NS(id=42),answer=AsyncMock(),edit_message_text=AsyncMock())
                with self.assertRaises(ApplicationHandlerStop):await runtime.delete_callback(NS(callback_query=q),NS(user_data={'music_delete':('token',0)}))
        db.execute.assert_not_awaited()

    async def test_document_caption_accepts_bot_mention(self):
        msg=NS(text=None,caption='/spotify@eccotrick_bot 2026-11',document=NS())
        m=runtime.MusicMessage(NS(effective_message=msg,effective_user=NS(id=42)),NS(bot=None),'apelido')
        self.assertEqual(m.caption,'/spotify 2026-11');self.assertEqual(m.display_name,'apelido')

    async def test_spotify_partial_history_does_not_invent_minutes(self):
        a,b=periodo('2026-11')
        class Response(Context):
            status=200
            async def json(self):return {'items':[{'played_at':'2026-11-20T12:00:00Z','track':{'id':'1','name':'Song','artists':[{'name':'Artist'}]}}]}
        with patch.object(core,'http',NS(get=lambda *args,**kwargs:Response())):
            data,caption=await core.mensal_spotify('access',a,b,'nickname')
        self.assertIsNone(data['minutos']);self.assertEqual(data['scrobbles'],1);self.assertIn('parcial',caption)

    async def test_render_returns_png_and_always_closes_page(self):
        page=NS(set_default_timeout=lambda n:None,route=AsyncMock(),goto=AsyncMock(),
                evaluate=AsyncMock(side_effect=[True,'data:image/png;base64,aW1hZ2U=']),close=AsyncMock())
        browser=NS(is_connected=lambda:True,new_page=AsyncMock(return_value=page))
        with patch.object(runtime,'_browser',browser):result=await runtime.render({'nickname':'x'})
        self.assertEqual(result,b'image');page.close.assert_awaited_once()

    async def test_render_failure_still_closes_page(self):
        page=NS(set_default_timeout=lambda n:None,route=AsyncMock(),goto=AsyncMock(side_effect=ValueError('failed')),close=AsyncMock())
        browser=NS(is_connected=lambda:True,new_page=AsyncMock(return_value=page))
        with patch.object(runtime,'_browser',browser):
            with self.assertRaises(ValueError):await runtime.render({})
        page.close.assert_awaited_once()


if __name__=='__main__':unittest.main()
