import unittest
from contextlib import contextmanager
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, patch
from telegram import Message, Chat, Sticker
from telegram.ext import filters
from handlers import admin_studio as studio


class StickerTests(unittest.IsolatedAsyncioTestCase):
    async def test_receive_and_reply_save(self):
        saved=[]
        @contextmanager
        def transaction():
            yield N(execute=lambda sql,args:saved.append(args))
        for reply in (False,True):
            sticker=N(file_id='transparent')
            msg=N(sticker=sticker,reply_to_message=N(sticker=sticker) if reply else None,reply_text=AsyncMock())
            update=N(effective_user=N(id=7),effective_message=msg)
            ctx=N(user_data={'radar_sticker_pending':True})
            with patch.object(studio,'SUPER_ADMINS',[7],create=True),patch.object(studio,'tx',transaction):
                await (studio.cmd_radar_sticker if reply else studio.handler_radar_sticker)(update,ctx)
            self.assertNotIn('radar_sticker_pending',ctx.user_data)
            msg.reply_text.assert_awaited_once()
        self.assertEqual(saved,[('security_alert_sticker','transparent')]*2)

    def test_sticker_filter_accepts_transparent_sticker(self):
        from datetime import datetime,timezone
        msg=Message(1,datetime.now(timezone.utc),Chat(7,'private'),sticker=Sticker('id','unique',512,512,False,False,'regular'))
        self.assertTrue(filters.Sticker.ALL.filter(msg))
