"""Follow MCP_GUIDE.md in a brand-new Django project with its own business app, then prove it works.

    <mcp python> mcp_server/tests/fresh_project.py [--django-python venv/bin/python]

The settings, URL and tool code are read out of the guide itself, so wrong instructions fail here.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument('--django-python', default=str(ROOT / 'venv/bin/python'))
py = ap.parse_args().django_python
guide = (ROOT / 'MCP_GUIDE.md').read_text()


def block(name):
    return re.search(rf'<!-- fresh-project: {name} -->\n```python\n(.*?)```', guide, re.S)[1]


with tempfile.TemporaryDirectory() as tmp:
    app = Path(tmp) / 'demo'
    app.mkdir()

    def run(*cmd):
        r = subprocess.run([str(c) for c in cmd], cwd=app, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'FAIL  {" ".join(map(str, cmd[1:4]))}\n{(r.stdout + r.stderr)[-3000:]}')
        return r.stdout + r.stderr

    run(py, '-m', 'django', 'startproject', 'demo', '.')
    for name in ('api', 'mcp_access'):
        shutil.copytree(ROOT / name, app / name, ignore=shutil.ignore_patterns('__pycache__', 'tests*.py' if name == 'api' else ''))
    shop = app / 'shop'
    (shop / 'migrations').mkdir(parents=True)
    for f in ('__init__.py', 'migrations/__init__.py'):
        (shop / f).write_text('')
    (shop / 'models.py').write_text('from django.db import models\n\n\nclass Product(models.Model):\n    name = models.CharField(max_length=80)\n    price = models.DecimalField(max_digits=8, decimal_places=2)\n')
    (shop / 'views.py').write_text('''from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET
import json

from .models import Product


def row(p):
    return {'id': p.pk, 'name': p.name, 'price': str(p.price)}


@staff_member_required
@require_GET
def products(request):
    return JsonResponse({'products': [row(p) for p in Product.objects.all()]})


@staff_member_required
def product(request, pk):
    p = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        price = json.loads(request.body)['price']
        if float(price) <= 0:
            return JsonResponse({'error': 'A price must be above zero.'}, status=400)
        p.price = price
        p.save()
        p.refresh_from_db()
    return JsonResponse(row(p))
''')
    (shop / 'mcp_tools.py').write_text(block('tools'))
    (shop / 'tests.py').write_text('''from mcp_access.tests.base import McpTestCase
from .models import Product


class ShopTools(McpTestCase):
    scopes = ('cms:read', 'products:read', 'products:manage')

    def test_price(self):
        p = Product.objects.create(name='Lamp', price='10.00')
        self.assertEqual(self.ok('list_products')['data']['products'][0]['name'], 'Lamp')
        self.approved('update_price', {'product_id': p.pk, 'price': '12.50'})
        p.refresh_from_db()
        self.assertEqual(str(p.price), '12.50')

    def test_the_views_own_rule_still_decides(self):
        p = Product.objects.create(name='Lamp', price='10.00')
        asked = self.run_tool('update_price', {'product_id': p.pk, 'price': '0.00'})
        self.approve(asked)
        self.assertIn('above zero', self.refused('invalid_input', 'apply_approved_action', {'approval_id': asked['approval']['id']})['error']['message'])

    def test_a_price_changed_meanwhile(self):
        p = Product.objects.create(name='Lamp', price='10.00')
        asked = self.run_tool('update_price', {'product_id': p.pk, 'price': '12.50'})
        self.approve(asked)
        Product.objects.update(price='11.00')
        self.refused('conflict', 'apply_approved_action', {'approval_id': asked['approval']['id']})

    def test_needs_the_permission(self):
        self.refused('permission_denied', 'list_products', scopes=['cms:read'])
''')
    settings = app / 'demo/settings.py'
    settings.write_text(settings.read_text().replace("INSTALLED_APPS = [", "INSTALLED_APPS = [\n    'rest_framework', 'rest_framework.authtoken', 'django_filters', 'api', 'shop',")
                        + "\nAUTH_USER_MODEL = 'api.CustomUser'\nMEDIA_ROOT = BASE_DIR / 'media'\n" + (ROOT / 'backend/settings.py').read_text().split('# ==================== REST FRAMEWORK')[1].split('\n', 1)[1].split('\n# ====')[0].replace('os.getenv(', '__import__("os").getenv(')
                        + '\n' + block('settings'))
    (app / 'demo/urls.py').write_text(f"from django.contrib import admin\nfrom django.urls import include, path\nfrom shop import views\n\nurlpatterns = [\n    {block('urls').strip()}\n    path('admin/', admin.site.urls),\n"
                                      "    path('cms/api/', include('api.urls')),\n    path('shop/products/', views.products),\n    path('shop/products/<int:pk>/', views.product),\n]\n")
    project = json.loads((ROOT / 'mcp_project.json').read_text())
    # The CMS lives at another address here, and this project has no public robots/sitemap routes.
    move = lambda route: re.sub(r'^api/', 'cms/api/', route)  # noqa: E731
    (app / 'mcp_project.json').write_text(json.dumps({'covered_by': {move(k): v for k, v in project['covered_by'].items()},
                                                      'partly': {move(k): v for k, v in project['partly'].items()},
                                                      'not_exposed': {move(k): v for k, v in project['not_exposed'].items() if not k.startswith(('robots', 'sitemap'))}}))
    run(py, 'manage.py', 'makemigrations', 'shop')
    # The two proofs do not depend on each other.
    e2e = subprocess.Popen([sys.executable, str(ROOT / 'mcp_server/tests/e2e.py'), '--django-python', py, '--manage', str(app / 'manage.py'), '--cms', '/cms/api', '--port', '8481'],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    out = run(py, 'manage.py', 'test', 'shop', 'mcp_access.tests.test_access')
    print('PASS  the project\'s own tools and the access rules:', re.search(r'Ran \d+ tests', out)[0])
    text = e2e.communicate()[0]
    print(text if e2e.returncode else 'PASS  live check in the new project: ' + text.strip().splitlines()[-1])
    sys.exit(e2e.returncode)
