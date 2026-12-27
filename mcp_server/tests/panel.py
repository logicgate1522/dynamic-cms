"""The panel page in a real browser, inside a page that plays the chat app:  python mcp_server/tests/panel.py   (needs playwright)"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PANEL = (Path(__file__).parents[1] / 'panel.html').read_text()
CSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'"      # what the standard gives a panel that declares no address
VIEW = {'title': 'Orders <img src=x onerror=parent.hacked=1>', 'note': '2 orders', 'parts': [
    {'figures': [{'label': 'Sales', 'value': 'SGD 1,240'}, {'label': 'Orders', 'value': '12'}]},
    {'heading': 'To send', 'rows': [{'title': 'BZ-10001', 'text': '<script>parent.hacked=1</script> A very-long-name' + 'x' * 120, 'side': 'SGD 519', 'badge': 'paid', 'tone': 'good', 'buttons': [
        {'label': 'Show', 'show': 'get_order', 'arguments': {'order_number': 'BZ-10001'}}, {'label': 'Ask', 'ask': 'Is BZ-10001 ready?'}, {'label': 'Look and decide', 'open': 'https://shop.example/a/1/'},
        {'label': 'Bad', 'open': 'javascript:parent.hacked=1'}]}]}, {'heading': 'Before', 'empty': 'Nothing.'}]}
HOST = """<!doctype html><body style="margin:0"><iframe id="f" sandbox="allow-scripts" style="width:100%;height:900px;border:0"></iframe><script>
window.got=[];const f=document.getElementById('f'),VIEW=__VIEW__;
window.tell=(m)=>f.contentWindow.postMessage({jsonrpc:'2.0',...m},'*');
addEventListener('message',(e)=>{const m=e.data;got.push(m);
 if(m.method==='ui/initialize')tell({id:m.id,result:{protocolVersion:'2026-01-26',hostContext:{theme:window.theme||'light'}}});
 if(m.method==='ui/notifications/initialized'){tell({method:'ui/notifications/tool-input',params:{arguments:{}}});tell({method:'ui/notifications/tool-result',params:{content:[],structuredContent:{},_meta:{view:VIEW}}});}
 if(m.method==='tools/call')tell({id:m.id,result:{content:[],_meta:{view:{title:'Order '+m.params.arguments.order_number}}}});
 if(m.method==='ui/message')tell({id:m.id,result:{}});
 if(m.method==='ui/open-link')tell({id:m.id,error:{code:-32000,message:'denied'}});
});
f.srcdoc=__PANEL__;</script>"""
passed = failed = 0


def check(name, ok, detail=''):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print('PASS ' if ok else 'FAIL ', name, '' if ok else str(detail)[:300])


with sync_playwright() as p:
    browser = p.chromium.launch()
    for width, theme in ((320, 'light'), (720, 'dark')):
        page = browser.new_page(viewport={'width': width, 'height': 950})
        asked = []
        page.on('request', lambda r: asked.append(r.url))
        page.add_init_script(f"window.theme='{theme}'")
        inner = PANEL.replace('<meta charset="utf-8">', f'<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{CSP}">')
        js = lambda v: json.dumps(v).replace('</', '<\\/')  # noqa: E731
        page.route('https://chat.example/', lambda route: route.fulfill(body=HOST.replace('__VIEW__', js(VIEW)).replace('__PANEL__', js(inner)), content_type='text/html'))
        page.goto('https://chat.example/')
        frame = page.frame_locator('#f')
        frame.get_by_text('BZ-10001', exact=True).wait_for()
        sent = lambda method: [m.get('params') for m in page.evaluate('got') if m.get('method') == method]  # noqa: E731
        check(f'{width}px: text of others stays text', page.evaluate('window.hacked') is None and frame.locator('img').count() == 0)
        check(f'{width}px: nothing is wider than the panel', frame.locator('body').evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth') == 0)
        check(f'{width}px: it tells its height', any(s['height'] > 100 for s in sent('ui/notifications/size-changed')))
        check(f'{width}px: it wears the theme of the app', frame.locator('html').evaluate('e => getComputedStyle(e).colorScheme') == theme)
        frame.get_by_role('button', name='Ask').click()
        frame.get_by_role('button', name='Look and decide').click()
        frame.get_by_text('Its address: https://shop.example/a/1/').wait_for()
        frame.get_by_role('button', name='Bad').click()
        check(f'{width}px: a question goes into the chat', sent('ui/message') == [{'role': 'user', 'content': [{'type': 'text', 'text': 'Is BZ-10001 ready?'}]}], sent('ui/message'))
        check(f'{width}px: only web addresses are opened; a refused one is shown', sent('ui/open-link') == [{'url': 'https://shop.example/a/1/'}], sent('ui/open-link'))
        if len(sys.argv) > 1:
            page.screenshot(path=f'{sys.argv[1]}/panel-{width}.png')
        frame.get_by_role('button', name='Show').click()
        frame.get_by_text('Order BZ-10001').wait_for()
        check(f'{width}px: one row in full, by a reading tool', [c['name'] for c in sent('tools/call')] == ['get_order'])
        page.evaluate("tell({method:'ui/notifications/tool-result',params:{content:[]}})")
        frame.get_by_text('The answer is in the chat.').wait_for()
        check(f'{width}px: no address is contacted', [u for u in asked if u.startswith('http') and 'chat.example' not in u] == [], asked)
        page.close()
    browser.close()
print(f'\n{passed} passed, {failed} failed')
sys.exit(bool(failed))
