"""Prévia atual, cache seguro, GIF/MP4 e painel compacto sem rede de produção."""
import asyncio,base64,io,json,tempfile,subprocess,os,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock,patch
from PIL import Image
from handlers import weekly
from handlers.beta_common import S

def raw_photo(color='red',fmt='PNG'):
    b=io.BytesIO();Image.new('RGB',(60,80),color).save(b,fmt);return b.getvalue()

class PanelTests(unittest.TestCase):
    def test_live_media_refresh_preserves_offer_price_purchase_and_token(self):
        cur=NS(execute=lambda *a:None,fetchall=lambda:[(8,'Bladee','new-photo','photo')])
        old=[dict(id=8,name='Bladee',file_id='old-gif',media_type='animation',price=80,bought=True,token='fixed')]
        new=weekly.refresh_media(cur,old)
        self.assertEqual(new[0]['file_id'],'new-photo');self.assertEqual(new[0]['media_type'],'photo')
        self.assertTrue(new[0]['bought']);self.assertEqual(new[0]['price'],80);self.assertEqual(new[0]['token'],'fixed')

    def test_caption_uses_premium_and_five_number_buttons_in_one_row(self):
        cards=[dict(name='<Nome longo>',effective_tier=i+1,bought=False,token='x') for i in range(5)]
        with patch.dict(S,{'obter_emoji_tier':lambda t:'<tg-emoji emoji-id="123">👤</tg-emoji>'}):
            caption,markup=weekly.panel('2026-11-30',cards)
        self.assertIn('emoji-id="123"',caption);self.assertIn('&lt;Nome longo&gt;',caption)
        self.assertNotIn('Tier',caption);self.assertNotIn('mesmo tier',caption)
        self.assertIn('<blockquote>',caption)
        self.assertEqual([b.text for b in markup.inline_keyboard[0]],list(weekly.NUMBERS))
        self.assertLess(len(caption),1024)

class MediaTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        weekly._ART_CACHE.clear();weekly._ART_PENDING.clear();weekly._IMAGE_CACHE.clear()

    async def test_successful_media_is_downloaded_once_then_invalidated_by_file_id(self):
        async def download(buf):buf.write(raw_photo())
        bot=NS(get_file=AsyncMock(return_value=NS(download_to_memory=download)))
        card=dict(id=8,file_id='old',media_type='photo')
        first=await weekly.art(bot,card);await asyncio.sleep(0)
        self.assertEqual(await weekly.art(bot,card),first);self.assertEqual(bot.get_file.await_count,1)
        card['file_id']='new';await weekly.art(bot,card)
        self.assertEqual(bot.get_file.await_count,2)

    async def test_failed_preview_is_retried_instead_of_cached(self):
        bot=NS(get_file=AsyncMock(side_effect=RuntimeError('temporary')))
        card=dict(id=8,file_id='retry',media_type='animation')
        await weekly.art(bot,card);await asyncio.sleep(0);await weekly.art(bot,card)
        self.assertEqual(bot.get_file.await_count,2);self.assertFalse(weekly._ART_CACHE)

    async def test_concurrent_opens_share_one_download(self):
        async def download(buf):await asyncio.sleep(.01);buf.write(raw_photo())
        bot=NS(get_file=AsyncMock(return_value=NS(download_to_memory=download)))
        card=dict(id=8,file_id='shared',media_type='photo')
        a,b=await asyncio.gather(weekly.art(bot,card),weekly.art(bot,card))
        self.assertEqual(a,b);self.assertEqual(bot.get_file.await_count,1)

    async def test_real_gif_produces_valid_small_first_frame(self):
        frame=weekly._photo(raw_photo('blue','GIF'))
        im=Image.open(io.BytesIO(base64.b64decode(frame.split(',')[1])))
        self.assertEqual(im.size,(300,400));self.assertEqual(im.format,'JPEG')

    async def test_real_mp4_with_index_at_end_is_read_from_seekable_file(self):
        import imageio_ffmpeg
        exe=imageio_ffmpeg.get_ffmpeg_exe()
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'test.mp4'
            subprocess.run([exe,'-v','error','-f','lavfi','-i','color=c=red:s=60x80:d=0.2','-frames:v','2','-pix_fmt','yuv420p',str(source)],check=True,capture_output=True,timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            raw=source.read_bytes()
        self.assertGreater(raw.find(b'moov'),raw.find(b'mdat'))
        async def download(buf):buf.write(raw)
        bot=NS(get_file=AsyncMock(return_value=NS(download_to_memory=download)))
        result=await weekly._load_art(bot,dict(id=8,file_id='mp4',media_type='animation'))
        im=Image.open(io.BytesIO(base64.b64decode(result.split(',')[1])))
        self.assertEqual(im.size,(300,400));self.assertGreater(im.getpixel((150,200))[0],200)

    async def test_preview_cache_reuses_composition_but_changes_for_out(self):
        data=dict(cards=[dict(art='test')],sold=[])
        with patch('handlers.weekly_render.render_fallback',return_value=b'image') as render:
            await weekly.render_panel(data);await weekly.render_panel(data)
            self.assertEqual(render.call_count,1)
            data['sold']=[1];await weekly.render_panel(data);self.assertEqual(render.call_count,2)

if __name__=='__main__':unittest.main()
