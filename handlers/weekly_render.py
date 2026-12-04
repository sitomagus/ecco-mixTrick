"""Mesmo fundo e selo oficiais; renderização de reserva sem navegador instalado."""
import base64,io
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps

ROOT=Path(__file__).resolve().parents[1]
def render_fallback(data):
    canvas=Image.open(ROOT/'assets/weekly-background.png').convert('RGBA')
    badge=Image.open(ROOT/'assets/weekly-out.png').convert('RGBA')
    font=ImageFont.load_default(size=24)
    for i,card in enumerate(data['cards']):
        x,y=90+i*330,193
        art=Image.open(io.BytesIO(base64.b64decode(card['art'].split(',',1)[1]))).convert('RGBA')
        art=ImageOps.fit(art,(300,400));mask=Image.new('L',(300,400),0)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,299,399),radius=10,fill=255)
        canvas.paste(art,(x,y),mask)
        if i+1 in data.get('sold',[]):
            tint=Image.new('RGBA',(300,400),(119,155,177,155));canvas.paste(Image.alpha_composite(art,tint),(x,y),mask)
            canvas.alpha_composite(badge,(x-30,y+102))
        draw=ImageDraw.Draw(canvas);draw.rounded_rectangle((x+7,y+8,x+51,y+45),radius=12,fill='#effaff',outline='white',width=2)
        draw.text((x+29,y+27),str(i+1),font=font,fill='#4e6e83',anchor='mm')
    output=io.BytesIO();canvas.convert('RGB').save(output,'PNG');return output.getvalue()
