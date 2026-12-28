"""What may be said, pictures in folders, and a product that is placed but never redrawn."""
import base64
import io
import json
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from PIL import Image, ImageChops

from api import prompts
from api.models import BrandFact, UploadedImage
from mcp_access import files

from .base import McpTestCase

CLAIM = {'kind': 'claim', 'text': 'Two years of warranty.', 'topic': 'Lamp', 'source': 'said by the user in this chat'}


class Facts(McpTestCase):
    def test_nothing_may_be_used_before_a_person_approves_it(self):
        made = self.ok('propose_brand_facts', {'facts': [CLAIM, {**CLAIM, 'text': 'two years of  Warranty'}]})['data']
        self.assertEqual((len(made['new']), len(made['known_already'])), (1, 1), 'the same sentence once')
        pk = made['new'][0]['fact_id']
        seen = self.ok('get_brand_facts')['data']
        self.assertEqual((seen['facts'], seen['waiting_for_a_decision']), ([], 1))
        asked = self.run_tool('decide_brand_facts', {'fact_ids': [pk], 'decision': 'approved'})
        self.assertIn('said by the user', str(asked))
        self.assertEqual(BrandFact.objects.get().status, 'proposed')
        self.approve(asked)
        self.ok('apply_approved_action', {'approval_id': asked['approval']['id']})
        self.assertEqual([f['text'] for f in self.ok('get_brand_facts')['data']['facts']], [CLAIM['text']])
        self.refused('conflict', 'decide_brand_facts', {'fact_ids': [pk], 'decision': 'rejected'})
        self.refused('invalid_input', 'propose_brand_facts', {'facts': [{**CLAIM, 'source': ''}]})
        self.refused('not_found', 'propose_brand_facts', {'facts': [{**CLAIM, 'text': 'Three years.', 'replaces': pk + 9}]})

    def test_a_new_wording_retires_the_old_one_only_when_approved(self):
        old = BrandFact.objects.create(kind='fact', text='It weighs 300 g.', status='approved')
        new = self.ok('propose_brand_facts', {'facts': [{**CLAIM, 'kind': 'fact', 'text': 'It weighs 280 g.', 'replaces': old.pk}]})['data']['new'][0]['fact_id']
        old.refresh_from_db()
        self.assertEqual(old.status, 'approved')
        asked = self.run_tool('decide_brand_facts', {'fact_ids': [new], 'decision': 'approved'})
        self.approve(asked)
        BrandFact.objects.filter(pk=new).update(text='It weighs 1 g.')
        self.refused('conflict', 'apply_approved_action', {'approval_id': asked['approval']['id']})
        BrandFact.objects.filter(pk=new).update(text='It weighs 280 g.')
        self.browse_as(get_user_model().objects.create_superuser('mcp-boss', 'boss@example.com', 'pw-for-tests'))
        self.client.post('/mcp-admin/brand/', {f'fact-{new}': 'approved'})
        old.refresh_from_db()
        self.assertEqual((old.status, BrandFact.objects.get(pk=new).status), ('retired', 'approved'))

    def test_copy_paste_prompts_carry_the_approved_ones_only(self):
        for kind, text, status in (('claim', 'Two years of warranty.', 'approved'), ('never', 'Do not say cheap.', 'approved'), ('claim', 'The best lamp.', 'proposed')):
            BrandFact.objects.create(kind=kind, text=text, status=status)
        prompt = prompts.page_prompt()
        self.assertIn('- Two years of warranty.', prompt)
        self.assertIn('Never say or show:\n- Do not say cheap.', prompt)
        self.assertNotIn('The best lamp', prompt)

    def test_the_owners_list_is_loaded_once_and_never_overrules_a_person(self):
        boss = get_user_model().objects.create_superuser('mcp-boss', 'boss@example.com', 'pw-for-tests')
        with tempfile.NamedTemporaryFile('w', suffix='.json') as f:
            json.dump([CLAIM, {'kind': 'missing', 'text': 'How large the screen is.', 'source': 'nobody has confirmed it'}], f)
            f.flush()
            with self.assertRaises(CommandError):
                call_command('brand_facts', f.name, by=self.staff.get_username(), stdout=io.StringIO())
            call_command('brand_facts', f.name, by=boss.get_username(), stdout=io.StringIO())
            self.assertEqual(BrandFact.objects.filter(status='approved', decided_by=boss).count(), 2)
            BrandFact.objects.filter(kind='claim').update(status='retired')
            call_command('brand_facts', f.name, by=boss.get_username(), stdout=io.StringIO())
        self.assertEqual((BrandFact.objects.count(), BrandFact.objects.filter(status='approved').count()), (2, 1))
        self.assertIn('Not known (leave it out, do not guess):\n- How large the screen is.', prompts.page_prompt())

    def test_the_page_is_for_a_superuser(self):
        fact = BrandFact.objects.create(kind='claim', text='<b>The best</b>')
        self.browse_as(self.staff)
        self.assertEqual((self.client.get('/mcp-admin/brand/').status_code, self.client.post('/mcp-admin/brand/', {f'fact-{fact.pk}': 'approved'}).status_code), (403, 403))
        self.browse_as(get_user_model().objects.create_superuser('mcp-boss', 'boss@example.com', 'pw-for-tests'))
        self.assertContains(self.client.get('/mcp-admin/brand/'), '&lt;b&gt;The best')
        self.client.post('/mcp-admin/brand/', {f'fact-{fact.pk}': 'rejected', 'fact-999': 'approved', 'kind': 'fact', 'text': 'Made of oak.', 'topic': 'Lamp'})
        fact.refresh_from_db()
        self.assertEqual((fact.status, BrandFact.objects.get(text='Made of oak.').status), ('rejected', 'approved'))
        self.assertEqual(BrandFact.objects.exclude(status='rejected').count(), 1)


def picture(size, colour, mode='RGB', hole=None):
    image = Image.new(mode, size, colour)
    if hole:
        cut = Image.effect_noise((size[0] - 2 * hole, size[1] - 2 * hole), 90).convert('RGBA')
        image = Image.new('RGBA', size, (0, 0, 0, 0))
        image.paste(cut, (hole, hole))
    out = io.BytesIO()
    image.save(out, 'PNG')
    return out.getvalue()


class Pictures(McpTestCase):
    def store(self, data, category='general'):
        row = UploadedImage(category=category, alt_text='A picture')
        row.image.save('x.png', SimpleUploadedFile('x.png', data, content_type='image/png'))
        row.save()
        self.addCleanup(row.image.delete, save=False)
        return row

    def test_the_product_is_only_made_smaller(self):
        product = picture((500, 700), None, hole=50)
        data, done = files.place(picture((1000, 800), (210, 200, 190)), product, 20, 50, 75, 'stands')
        at = done['product']
        self.assertEqual((at['width'], at['height'], at['left'], at['top'] + at['height']), (200, 300, 400, 600))
        result = Image.open(io.BytesIO(data)).convert('L').crop((at['left'], at['top'], at['left'] + 200, at['top'] + 300))
        wanted = Image.open(io.BytesIO(product)).crop((50, 50, 450, 650)).resize((200, 300), Image.Resampling.LANCZOS).convert('L')
        difference = ImageChops.difference(result, wanted)
        self.assertLess(max(difference.getdata()), 24, 'only what JPEG changes')
        self.assertEqual(Image.open(io.BytesIO(data)).getpixel((20, 20)), (210, 200, 190))

    def test_a_haze_around_the_cut_out_does_not_make_it_float(self):
        image = Image.new('RGBA', (400, 400), (0, 0, 0, 0))
        image.paste((0, 0, 0, 12), (60, 60, 340, 390))
        image.paste((10, 20, 30, 255), (100, 100, 300, 300))
        out = io.BytesIO()
        image.save(out, 'PNG')
        data, done = files.place(picture((1000, 800), 'white'), out.getvalue(), 20, 50, 75, 'none')
        self.assertEqual((done['product']['width'], done['product']['height']), (200, 200))
        self.assertLess(Image.open(io.BytesIO(data)).convert('L').getpixel((500, 597)), 40, 'it stands exactly where it was asked to')

    def test_what_would_spoil_the_product_is_refused(self):
        scene, product = self.store(picture((1000, 800), 'white')), self.store(picture((300, 300), None, hole=20))
        solid = self.store(picture((300, 300), 'red'))
        ask = {'scene_image_id': scene.pk, 'product_image_id': product.pk, 'alt_text': 'A lamp on a table'}
        for change, word in (({'product_image_id': solid.pk}, 'no transparent background'), ({'width_percent': 60}, 'too small'), ({'width_percent': 25, 'centre_percent': 2}, 'cut off by the edge')):
            self.assertIn(word, str(self.refused('invalid_input', 'place_product_on_scene', {**ask, **change})))
        self.refused('not_found', 'place_product_on_scene', {**ask, 'scene_image_id': 99999})
        made = self.ok('place_product_on_scene', {**ask, 'width_percent': 25, 'shadow': 'hangs'})
        self.addCleanup(lambda: UploadedImage.objects.get(pk=made['data']['image_id']).image.delete(save=False))
        row = UploadedImage.objects.get(pk=made['data']['image_id'])
        self.assertEqual((row.category, row.alt_text, row.caption), ('composed', 'A lamp on a table', f'Made from image {product.pk} on image {scene.pk}'))
        self.assertTrue(base64.b64decode(made['image']['data']).startswith(b'\xff\xd8'))

    def test_a_scene_keeps_its_own_good_place(self):
        """CMS-050: with nothing given, the product stood half on the floor and half in front of a platform, and the answer called it done."""
        scene, product = self.store(picture((1000, 800), 'white'), 'scenes'), self.store(picture((500, 500), None, hole=50))
        ask = {'scene_image_id': scene.pk, 'product_image_id': product.pk, 'alt_text': 'A lamp on a table'}
        def made(**more):
            r = self.ok('place_product_on_scene', {**ask, **more})
            self.addCleanup(lambda: UploadedImage.objects.get(pk=r['data']['image_id']).image.delete(save=False))
            return r['data'], ' '.join(r['warnings'])
        data, said = made()
        self.assertEqual(data['place_guessed'], ['width_percent', 'centre_percent', 'bottom_percent'])
        self.assertIn('NOT READY to show', said)
        self.assertIn('Look at the picture in this answer before you show it', said)
        place = {'width': 30, 'centre': 74, 'bottom': 77}
        self.ok('update_image_details', {'image_id': scene.pk, 'product_place': place})
        self.assertEqual(self.ok('get_image', {'image_id': scene.pk})['data']['product_place'], place)
        data, said = made()
        self.assertEqual((data['place'], data['place_guessed']), ({'width_percent': 30, 'centre_percent': 74, 'bottom_percent': 77}, []))
        self.assertNotIn('NOT READY', said)
        self.assertEqual(data['product']['top'] + data['product']['height'], 616)
        self.assertEqual(made(width_percent=20)[0]['place'], {'width_percent': 20, 'centre_percent': 74, 'bottom_percent': 77}, 'what is asked for wins')
        self.refused('invalid_input', 'update_image_details', {'image_id': scene.pk, 'product_place': {**place, 'bottom': 300}})

    def test_a_search_without_a_hit_names_the_folders(self):
        """CMS-050: a search for a word nobody had written down looked like "there is no such picture"."""
        row = self.store(picture((20, 20), 'red'), 'scenes')
        UploadedImage.objects.filter(pk=row.pk).update(alt_text='An empty room with a round platform')
        none = self.ok('list_images', {'search': 'marble'})['data']
        self.assertEqual((none['images'], none['folders']), ([], [{'folder': 'scenes', 'images': 1}]))
        self.assertIn('list_image_folders', none['next'])
        self.assertEqual(self.ok('list_images', {'search': 'platform empty'})['data']['total'], 1)
        self.assertNotIn('folders', self.ok('list_images', {'search': 'platform'})['data'])

    def test_folders(self):
        a, b = self.store(picture((20, 20), 'red')), self.store(picture((20, 20), 'blue'))
        self.ok('move_images', {'image_ids': [a.pk], 'folder': 'logos'})
        self.assertIn({'folder': 'logos', 'images': 1}, self.ok('list_image_folders')['data']['folders'])
        self.assertEqual([i['id'] for i in self.ok('list_images', {'folder': 'Logos'})['data']['images']], [a.pk])
        self.refused('not_found', 'move_images', {'image_ids': [b.pk, 99999], 'folder': 'logos'})
        self.refused('invalid_input', 'move_images', {'image_ids': [b.pk], 'folder': '../x'})
        b.refresh_from_db()
        self.assertEqual(b.category, 'general')
