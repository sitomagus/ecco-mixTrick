"""Regenera o PNG estático oficial a partir do HTML/CSS e do JSON."""
import argparse,json,os,subprocess,tempfile,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--data',type=Path,default=ROOT/'assets/templates/vitrine.json')
    parser.add_argument('--output',type=Path,default=ROOT/'assets/vitrine.png')
    parser.add_argument('--browser',default=os.getenv('MUSIC_BROWSER_EXECUTABLE'))
    args=parser.parse_args();data=json.loads(args.data.read_text(encoding='utf-8'))
    if len(data['rows'])!=6:parser.error('O template oficial requer seis linhas.')
    if os.name=='nt' and args.browser:
        with tempfile.TemporaryDirectory(prefix='ecco-vitrine-',dir=ROOT/'assets/templates') as folder:
            temp=Path(folder);html=(ROOT/'assets/templates/vitrine.html').read_text(encoding='utf-8')
            html=html.replace('window.VITRINE_DATA_OVERRIDE || ',json.dumps(data,ensure_ascii=False)+' || ',1)
            (temp/'vitrine.html').write_text(html,encoding='utf-8')
            startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
            subprocess.run([args.browser,'--headless=new','--disable-gpu','--hide-scrollbars','--no-first-run',
                '--window-size=1800,1200','--virtual-time-budget=4000','--user-data-dir='+str(temp/'profile'),
                '--screenshot='+str(temp/'vitrine.png'),(temp/'vitrine.html').as_uri()],
                startupinfo=startup,capture_output=True,timeout=45,check=True)
            if not (temp/'vitrine.png').is_file():raise RuntimeError('O navegador não gerou o PNG.')
            args.output.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(temp/'vitrine.png',args.output)
        print(args.output);return
    with sync_playwright() as p:
        options={'headless':True}
        if args.browser:options['executable_path']=args.browser
        browser=p.chromium.launch(**options)
        try:
            page=browser.new_page(viewport={'width':1800,'height':1200},device_scale_factor=1)
            page.add_init_script('window.VITRINE_DATA_OVERRIDE='+json.dumps(data,ensure_ascii=False)+';')
            page.goto((ROOT/'assets/templates/vitrine.html').as_uri())
            page.evaluate('() => window.eccoReady')
            args.output.parent.mkdir(parents=True,exist_ok=True)
            page.screenshot(path=str(args.output),full_page=True)
        finally:browser.close()
    print(args.output)

if __name__=='__main__':main()
