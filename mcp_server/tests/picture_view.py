"""The page that hands a picture to the chat app, in a real browser, against a stand-in for ChatGPT and for any other MCP Apps host.

    <python with playwright> mcp_server/tests/picture_view.py
"""
import base64
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

VIEW = (Path(__file__).resolve().parents[1] / 'picture_view.html').read_text()
PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
RESULT = {'content': [], 'structuredContent': {}, '_meta': {'picture': {'data': PNG, 'mime_type': 'image/png'}}}
CHATGPT = '''window.log = []; window.openai = {toolResponseMetadata: %s,
  uploadFile: async (f) => { log.push(['upload', f.size, f.type]); return {fileId: 'file_1'}; }, setWidgetState: (s) => log.push(['state', s]), sendFollowUpMessage: (m) => log.push(['ask', m])};'''
HOST = '''<iframe id="v" sandbox="allow-scripts"></iframe><script>window.log = [];
addEventListener('message', ({data, source}) => { log.push(data);
  if (data.method === 'ui/initialize') source.postMessage({jsonrpc: '2.0', id: data.id, result: {}}, '*');
  if (data.method === 'ui/notifications/initialized') source.postMessage({jsonrpc: '2.0', method: 'ui/notifications/tool-result', params: %s}, '*'); });
document.getElementById('v').srcdoc = %s;</script>'''

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.add_init_script(CHATGPT % json.dumps({'status': 'ok', 'mcp_tool_result': RESULT}))
    page.route('**/*', lambda r: r.fulfill(body=VIEW, content_type='text/html'))
    page.goto('https://view.test/')
    page.click('#ask')
    log = page.evaluate('log')
    assert log[0] == ['upload', len(base64.b64decode(PNG)), 'image/png'] and log[1][1]['imageIds'] == ['file_1'] and log[2][0] == 'ask' and len(log) == 3, log
    assert page.evaluate("document.getElementById('picture').naturalWidth") == 1
    print('PASS  ChatGPT gets the file, once, and is told to look at it')
    page = browser.new_page()
    page.set_content(HOST % (json.dumps(RESULT), json.dumps(VIEW).replace('</', '<\\/')))
    page.frame_locator('#v').locator('#ask').click()
    page.wait_for_function("log.some((m) => m.method === 'ui/message')")
    sent = [m for m in page.evaluate('log') if m.get('method') == 'ui/update-model-context']
    assert len(sent) == 1 and sent[0]['params']['content'][0]['data'] == PNG, sent
    print('PASS  another app is offered the picture in the standard way')
    browser.close()
