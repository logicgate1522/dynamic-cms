"""Long jobs: what they may do, what stops them, and that nothing happens twice."""
import json
import threading
import time
import uuid
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from oauth2_provider.models import get_access_token_model, get_refresh_token_model

from api.models import PageSEO, Redirect
from mcp_access import jobs, registry, tokens
from mcp_access.models import McpApproval, McpCall, McpControl, McpJob, McpJobStep

from .base import ON, McpTestCase, McpTools
from .test_eyes import SEEN


class Killed(BaseException):
    """The worker's process ends here: nothing after it runs."""


def texts(n):
    return {'changes': [{'path': f'/p{i}', 'title': f'New title {i}'} for i in range(n)]}


REDIRECT = {'tool': 'create_redirect', 'arguments': {'source': '/old', 'destination': '/p0'}}


class JobTools(McpTools):
    def setUp(self):
        super().setUp()
        for i in range(8):
            PageSEO.objects.create(path=f'p{i}', data={'seoTitle': f'Old title {i}'})
        jobs.seen()
        self.token, self.worker = self.renewable(), uuid.uuid4()

    def renewable(self, **kw):
        """A connection as ChatGPT has it: a short access token and a way to renew it."""
        token = self.make_token(**kw)
        get_refresh_token_model().objects.create(user=token.user, application=self.app, token=token.raw + 'r', access_token=token, token_family=uuid.uuid4(), resource=token.resource)
        return token

    def planned(self, job='change_search_texts', options=None, **kw):
        return self.ok('plan_job', {'job': job, 'options': texts(3) if options is None else options}, token=kw.pop('token', self.token), **kw)

    def started(self, *args, **kw):
        made = self.planned(*args, **kw)['data']['job_id']
        self.ok('start_job', {'job_id': made}, token=kw.get('token', self.token))
        return McpJob.objects.get(pk=made)

    def turn(self, job, times=1):
        """The worker's next steps, without the pauses between them."""
        for _ in range(times):
            McpJob.objects.filter(pk=job.pk, status__in=McpJob.OPEN).update(next_at=timezone.now())
            jobs.work_once(self.worker)
        job.refresh_from_db()
        return job

    def finish(self, job):
        return self.turn(job, 2 * job.steps.count() + 2)

    def look(self, job, **kw):
        return self.ok('get_job', {'job_id': str(job.pk)}, token=kw.get('token', self.token))['data']

    def steps(self, job):
        return list(job.steps.values_list('status', flat=True))

    def title(self, i):
        return PageSEO.objects.get(path=f'p{i}').data.get('seoTitle')

    def die(self, job, where):
        with mock.patch(where, side_effect=Killed), self.assertRaises(Killed):
            self.turn(job)
        self.assertFalse(jobs.work_once(uuid.uuid4()), 'another worker took a job that is still claimed')
        McpJob.objects.filter(pk=job.pk).update(lease_until=timezone.now() - timedelta(seconds=1))


@override_settings(**ON)
class Jobs(JobTools, McpTestCase):
    def test_a_plan_shows_everything_and_does_nothing(self):
        made = self.planned()
        self.assertEqual([(c['before'], c['after']) for c in made['changes']], [(f'Old title {i}', f'New title {i}') for i in range(3)])
        self.assertIn('live', made['warnings'][0])
        self.assertFalse(jobs.work_once(self.worker))
        self.assertEqual((self.title(0), McpJob.objects.get().status), ('Old title 0', 'planned'))

    def test_it_runs_step_by_step_through_the_gateway(self):
        job = self.finish(self.started())
        self.assertEqual((job.status, [self.title(i) for i in range(4)]), ('done', ['New title 0', 'New title 1', 'New title 2', 'Old title 3']))
        self.assertEqual(McpCall.objects.filter(tool='update_page_seo', status='completed', user=self.staff, client_name='Test client').count(), 3)
        seen = self.look(job)
        self.assertEqual((seen['progress'], seen['summary']['changed']), ('3 of 3 steps', ['/p0', '/p1', '/p2']))
        self.assertIn('restore_page_seo', seen['steps'][0]['result']['recovery'])

    def test_starting_twice_starts_once(self):
        job = self.started()
        self.assertIn('already running', self.ok('start_job', {'job_id': str(job.pk)}, token=self.token)['warnings'][0])
        self.finish(job)
        self.refused('conflict', 'start_job', {'job_id': str(job.pk)}, token=self.token)

    def test_what_cannot_be_planned(self):
        steps = lambda tool, **a: {'steps': [{'tool': tool, 'arguments': a}]}  # noqa: E731
        for code, name, options in (
                ('not_found', 'format_disk', {}), ('invalid_input', 'change_search_texts', {'pages': 1}), ('not_found', 'change_search_texts', {'changes': [{'path': '/none', 'title': 'A title'}]}),
                ('invalid_input', 'change_search_texts', {'changes': [{'path': '/p1', 'title': 'A title'}, {'path': 'p1', 'title': 'B title'}]}),
                ('invalid_input', 'several_calls', {'steps': []}), ('invalid_input', 'several_calls', {'steps': [REDIRECT] * (jobs.MAX_STEPS + 1)}),
                ('invalid_input', 'several_calls', steps('list_form_messages', form='contact')), ('invalid_input', 'several_calls', steps('create_redirect', source='http://x')),
                ('permission_denied', 'several_calls', steps('no_such_tool')),
                *(('invalid_input', 'several_calls', steps(t)) for t in ('start_job', 'plan_job', 'cancel_job', 'apply_approved_action', 'create_image_upload_link', 'save_chat_image'))):
            with self.subTest(name, options=str(options)[:80]):
                self.refused(code, 'plan_job', {'job': name, 'options': options}, token=self.token)
        self.assertFalse(McpJob.objects.exists())

    def test_more_than_five_pages_start_only_from_the_approval_page(self):
        made = self.planned(options=texts(7))
        ask = {'job_id': made['data']['job_id']}
        self.assertIn('start_large_job', made['data']['next'])
        self.refused('requires_approval', 'start_job', ask, token=self.token)
        asked = self.run_tool('start_large_job', ask, token=self.token)
        self.assertEqual([(c['before'], c['after']) for c in asked['changes']], [(f'Old title {i}', f'New title {i}') for i in range(7)])
        self.refused('requires_approval', 'apply_approved_action', {'approval_id': asked['approval']['id']}, token=self.token)
        self.browse_as(self.staff)
        page = self.client.get(f'/mcp-admin/approvals/{asked["approval"]["id"]}/').content.decode()
        for i in range(7):
            self.assertIn(f'Search texts of /p{i}: title', page)
            self.assertIn(f'Old title {i}', page)
            self.assertIn(f'New title {i}', page)
        self.approve(asked)
        job = McpJob.objects.get()
        self.assertEqual((job.status, self.title(0)), ('planned', 'Old title 0'), 'the click alone starts nothing')
        self.ok('apply_approved_action', {'approval_id': asked['approval']['id']}, token=self.token)
        self.assertEqual([self.finish(McpJob.objects.get()).status, *(self.title(i) for i in range(8))], ['done', *(f'New title {i}' for i in range(7)), 'Old title 7'])

    def test_what_changed_after_the_approval_starts_nothing(self):
        ask = {'job_id': self.planned(options=texts(6))['data']['job_id']}
        asked = self.run_tool('start_large_job', ask, token=self.token)
        self.approve(asked)
        PageSEO.objects.filter(path='p3').update(data={'seoTitle': 'By hand'})
        self.refused('conflict', 'apply_approved_action', {'approval_id': asked['approval']['id']}, token=self.token)
        self.refused('conflict', 'start_large_job', ask, token=self.token)
        self.assertEqual((McpJob.objects.get().status, self.title(0), self.title(3)), ('planned', 'Old title 0', 'By hand'))

    def test_the_limit_has_no_way_around_it_and_is_not_in_the_way(self):
        many = {'steps': [{'tool': 'update_page_seo', 'arguments': {'path': f'/p{i}', 'title': 'Any title'}} for i in range(6)]}
        self.refused('invalid_input', 'plan_job', {'job': 'several_calls', 'options': many}, token=self.token)
        five = {'job_id': self.planned(options=texts(5))['data']['job_id']}
        self.refused('conflict', 'start_large_job', five, token=self.token)
        self.ok('start_job', five, token=self.token)
        self.refused('conflict', 'start_large_job', five, token=self.token)

    def test_every_change_that_may_be_a_step_leaves_no_secret(self):
        alone = {n for n, c in registry.capabilities().items() if c.risk != 'read' and c.alone}
        self.assertLessEqual({'plan_job', 'start_job', 'start_large_job', 'cancel_job', 'apply_approved_action', 'create_image_upload_link', 'save_chat_image'}, alone)

    def test_a_job_can_do_no_more_than_the_connection_that_starts_it(self):
        self.refused('permission_denied', 'plan_job', {'job': 'change_search_texts', 'options': texts(1)}, scopes=['cms:read'])
        made = self.planned()['data']['job_id']
        weak = self.renewable(scopes=['cms:read'])
        self.ok('start_job', {'job_id': made}, token=weak)   # the strong plan, started by a weak connection
        job = self.finish(McpJob.objects.get(pk=made))
        self.assertEqual((self.steps(job), self.title(0)), (['failed'] * 3, 'Old title 0'))
        self.assertNotIn('summary', self.look(job, token=weak))

    def test_a_scope_given_later_does_not_reach_a_running_job(self):
        weak = self.renewable(scopes=['cms:read'])
        made = self.planned()['data']['job_id']
        self.ok('start_job', {'job_id': made}, token=weak)
        get_access_token_model().objects.filter(pk=weak.pk).update(scope='cms:read seo:write')
        self.assertEqual(self.steps(self.turn(McpJob.objects.get(pk=made)))[0], 'failed')

    def test_other_people_do_not_see_it(self):
        job, other = self.started(), self.make_user('other', is_staff=True)
        for tool in ('get_job', 'start_job', 'cancel_job'):
            self.refused('not_found', tool, {'job_id': str(job.pk)}, user=other)
        self.assertEqual(self.ok('get_job', user=other)['data']['jobs'], [])

    # ---- access ends

    def ends(self, change, words):
        job = self.turn(self.started())
        self.assertEqual(self.steps(job), ['done', 'ready', 'ready'])
        change()
        self.turn(job, 3)
        self.assertEqual((job.status, self.steps(job), self.title(1)), ('stopped', ['done', 'ready', 'ready'], 'Old title 1'))
        self.assertIn(words, job.reason)
        return job

    def test_disconnecting_ends_it(self):
        self.ends(lambda: tokens.revoke_user(self.staff), 'no longer connected')

    def test_losing_staff_rights_ends_it(self):
        self.ends(lambda: get_user_model().objects.filter(pk=self.staff.pk).update(is_staff=False), 'no longer')

    def test_the_off_switch_ends_it_and_on_does_not_revive_it(self):
        job = self.ends(lambda: McpControl.objects.update(enabled=False), 'switched off')
        McpControl.objects.update(enabled=True)
        self.assertEqual(self.turn(job, 2).status, 'stopped')

    def test_a_connection_left_alone_for_a_month_ends_it(self):
        def idle():
            get_access_token_model().objects.update(expires=timezone.now() - timedelta(days=31))
        self.ends(idle, 'no longer connected')

    def test_a_connection_that_cannot_renew_ends_with_its_token(self):
        self.token = self.make_token()
        self.ends(lambda: get_access_token_model().objects.update(expires=timezone.now() - timedelta(seconds=1)), 'no longer connected')

    def test_a_tool_switched_off_is_not_used(self):
        job = self.turn(self.started())
        McpControl.objects.update(disabled_tools=['update_page_seo'])
        self.assertEqual(self.steps(self.finish(job)), ['done', 'failed', 'failed'])

    def test_a_job_cannot_reach_a_closed_tool(self):
        redirect, job = {'steps': [REDIRECT]}, self.turn(self.started())
        McpControl.objects.update(only_listed=True, open_tools=['plan_job', 'start_job', 'get_job', 'create_redirect'])
        self.assertEqual(self.steps(self.finish(job)), ['done', 'failed', 'failed'])
        self.refused('permission_denied', 'plan_job', {'job': 'change_search_texts', 'options': texts(1)}, token=self.token)
        made = self.planned('several_calls', redirect)['data']['job_id']
        McpControl.objects.update(open_tools=['plan_job', 'start_job', 'get_job'])
        self.ok('start_job', {'job_id': made}, token=self.token)
        self.assertEqual(self.finish(McpJob.objects.get(pk=made)).status, 'paused')
        self.assertFalse(Redirect.objects.exists())
        McpControl.objects.update(open_tools=[])
        for tool in ('plan_job', 'start_job', 'start_large_job'):
            self.refused('not_found', tool, {'job_id': made}, token=self.token)

    def test_it_outlives_the_access_token_and_follows_a_real_renewal(self):
        self.app.redirect_uris, self.app.client_id = 'https://client.example/cb', 'test-client'
        self.app.save()
        refresh = 'first-refresh-token'
        get_refresh_token_model().objects.filter(access_token=self.token).delete()
        get_refresh_token_model().objects.create(user=self.staff, application=self.app, token=refresh, access_token=self.token, token_family=uuid.uuid4(), resource=self.token.resource)
        job = self.turn(self.started())
        get_access_token_model().objects.update(expires=timezone.now() - timedelta(minutes=1))       # the app is idle
        self.assertEqual(self.steps(self.turn(job)), ['done', 'done', 'ready'])
        answer = self.client.post('/oauth/token/', {'grant_type': 'refresh_token', 'refresh_token': refresh, 'client_id': 'test-client'}, secure=True)
        self.assertEqual(answer.status_code, 200, answer.content)
        self.assertEqual(self.finish(job).status, 'done')
        job = self.started(token=get_access_token_model().objects.latest('pk'))
        self.client.post('/oauth/revoke/', {'token': answer.json()['refresh_token'], 'client_id': 'test-client'}, secure=True)
        self.assertEqual(self.turn(job).status, 'stopped')

    # ---- approvals

    def with_approval(self, before=(), after=()):
        job = self.started('several_calls', {'steps': [*before, REDIRECT, *after]})
        self.turn(job, len(before) + 1)
        self.assertEqual(job.status, 'waiting')
        return job, {'status': 'approval_required', 'approval': next(s for s in self.look(job)['steps'] if s['status'] == 'asked')['approval']}

    SEO = {'tool': 'update_page_seo', 'arguments': {'path': '/p1', 'title': 'After the redirect'}}

    def test_it_waits_for_a_person_and_goes_on(self):
        job, asked = self.with_approval(after=[self.SEO])
        self.turn(job, 3)
        self.assertEqual((job.status, Redirect.objects.count(), self.title(1)), ('waiting', 0, 'Old title 1'))
        self.approve(asked)
        self.finish(job)
        self.assertEqual((job.status, Redirect.objects.count(), self.title(1)), ('done', 1, 'After the redirect'))
        self.assertEqual(self.pending(asked).status, 'done')

    def test_the_assistant_may_apply_it_itself_and_it_still_happens_once(self):
        job, asked = self.with_approval()
        self.approve(asked)
        self.ok('apply_approved_action', {'approval_id': asked['approval']['id']}, token=self.token)
        self.assertEqual((self.finish(job).status, Redirect.objects.count()), ('done', 1))

    def test_a_rejection_ends_it(self):
        job, asked = self.with_approval(after=[self.SEO])
        self.browse_as(self.staff)
        self.client.post(f'/mcp-admin/approvals/{asked["approval"]["id"]}/', {'decision': 'reject'})
        self.finish(job)
        self.assertEqual((job.status, Redirect.objects.count(), self.title(1)), ('stopped', 0, 'Old title 1'))
        self.assertIn('rejected', job.reason)

    def test_an_expired_approval_asks_what_to_do(self):
        job, asked = self.with_approval(after=[self.SEO])
        McpApproval.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.finish(job)
        self.assertEqual((job.status, self.title(1)), ('paused', 'Old title 1'))
        self.refused('invalid_input', 'start_job', {'job_id': str(job.pk)}, token=self.token)
        self.ok('start_job', {'job_id': str(job.pk), 'step': 'again'}, token=self.token)
        self.turn(job)
        again = self.look(job)['steps'][0]['approval']
        self.assertNotEqual(again['id'], asked['approval']['id'])
        self.approve({'status': 'approval_required', 'approval': again})
        self.assertEqual((self.finish(job).status, Redirect.objects.count()), ('done', 1))

    def test_what_was_approved_must_still_be_true(self):
        job, asked = self.with_approval()
        self.approve(asked)
        PageSEO.objects.create(path='old', data={})
        self.finish(job)
        self.assertEqual((job.status, Redirect.objects.count()), ('paused', 0))
        self.assertIn('changed after the approval', job.reason)

    def test_an_approval_that_died_halfway_is_not_done_again(self):
        job, asked = self.with_approval()
        self.approve(asked)
        McpApproval.objects.update(status='running')
        self.assertEqual(self.turn(job, 3).status, 'waiting')      # the assistant may be applying it at this moment
        McpApproval.objects.update(expires_at=timezone.now() - timedelta(minutes=11))
        self.assertEqual((self.turn(job).status, self.steps(job)), ('paused', ['unclear']))

    def test_ending_the_job_withdraws_its_open_approval(self):
        for end in (lambda job: self.ok('cancel_job', {'job_id': str(job.pk)}, token=self.token), lambda job: (McpControl.objects.update(enabled=False), self.turn(job))):
            job, asked = self.with_approval()
            self.approve(asked)
            end(job)
            self.assertEqual(self.pending(asked).status, 'rejected')
            McpControl.objects.update(enabled=True)
            self.refused('conflict', 'apply_approved_action', {'approval_id': asked['approval']['id']}, token=self.token)
        self.assertFalse(Redirect.objects.exists())

    # ---- cancel

    def test_cancel(self):
        job = self.turn(self.started())
        self.assertEqual(self.ok('cancel_job', {'job_id': str(job.pk)}, token=self.token)['data']['steps_done'], 1)
        self.finish(job)
        self.assertEqual((job.status, self.steps(job)), ('cancelled', ['done', 'ready', 'ready']))
        self.refused('conflict', 'cancel_job', {'job_id': str(job.pk)}, token=self.token)

    def test_cancel_during_a_call_keeps_what_it_did_and_starts_nothing_more(self):
        job, real = self.started(), jobs.gateway.invoke_for

        def meanwhile(*args):
            said = self.ok('cancel_job', {'job_id': str(job.pk)}, token=self.token)
            self.assertIn('still finishes', said['warnings'][0])
            return real(*args)
        with mock.patch.object(jobs.gateway, 'invoke_for', meanwhile):
            self.turn(job)
        self.finish(job)
        self.assertEqual((job.status, self.steps(job), self.title(1)), ('cancelled', ['done', 'ready', 'ready'], 'Old title 1'))

    def test_cancel_while_the_approval_is_being_asked(self):
        job, real = self.started('several_calls', {'steps': [REDIRECT]}), jobs.gateway.invoke_for

        def meanwhile(*args):
            result = real(*args)
            jobs.cancel(McpJob.objects.get(pk=job.pk))
            return result
        with mock.patch.object(jobs.gateway, 'invoke_for', meanwhile):
            self.turn(job)
        self.assertEqual((job.status, McpApproval.objects.get().status), ('cancelled', 'rejected'))

    def test_staff_stop_it_on_their_page(self):
        job = self.started()
        self.browse_as(self.staff)
        self.assertContains(self.client.get('/mcp-admin/'), str(job.pk))
        self.client.post('/mcp-admin/', {'action': 'stop-job', 'job': str(job.pk)})
        self.assertEqual(self.turn(job).status, 'cancelled')
        self.browse_as(self.make_user('other', is_staff=True))
        self.assertEqual(self.client.post('/mcp-admin/', {'action': 'stop-job', 'job': str(job.pk)}).status_code, 404)

    # ---- the worker is killed

    def test_killed_before_the_call(self):
        job = self.started()
        self.die(job, 'mcp_access.jobs.gateway.invoke_for')
        self.assertEqual(self.finish(job).status, 'done')
        self.assertEqual(PageSEO.objects.get(path='p0').history.count(), 1)

    def test_killed_during_a_change_never_repeats_it(self):
        job = self.started()
        self.die(job, 'mcp_access.capabilities.seo.changes_between')      # after the change, before it was reported
        self.turn(job, 3)
        self.assertEqual((job.status, self.steps(job), self.title(0)), ('paused', ['unclear', 'ready', 'ready'], 'New title 0'))
        self.ok('start_job', {'job_id': str(job.pk), 'step': 'again'}, token=self.token)
        self.finish(job)                                                  # it sees the new text there and leaves it alone
        self.assertEqual((job.status, self.steps(job), PageSEO.objects.get(path='p0').history.count()), ('done', ['failed', 'done', 'done'], 1))

    def test_killed_after_the_call_takes_the_answer_from_the_log(self):
        job = self.started()
        self.die(job, 'mcp_access.jobs._kept')
        self.finish(job)
        self.assertEqual((job.status, PageSEO.objects.get(path='p0').history.count(), McpCall.objects.filter(tool='update_page_seo').count()), ('done', 1, 3))
        self.assertIn('restarted', self.look(job)['steps'][0]['note'])

    def test_killed_while_applying_an_approval(self):
        job, asked = self.with_approval()
        self.approve(asked)
        self.die(job, 'mcp_access.jobs._kept')
        self.assertEqual((self.finish(job).status, Redirect.objects.count()), ('done', 1))

    def test_killed_while_asking_leaves_no_second_open_request(self):
        job = self.started('several_calls', {'steps': [REDIRECT]})
        with mock.patch('mcp_access.jobs._set', side_effect=Killed), self.assertRaises(Killed):
            self.turn(job)
        McpJob.objects.update(lease_until=timezone.now() - timedelta(seconds=1))
        self.turn(job, 2)
        self.assertEqual(sorted(McpApproval.objects.values_list('status', flat=True)), ['pending', 'rejected'])

    def test_a_worker_that_lost_its_claim_changes_nothing(self):
        job = self.started()
        old = jobs.claim(self.worker)
        McpJob.objects.filter(pk=job.pk).update(worker=uuid.uuid4())
        with self.assertRaises(jobs.Lost):
            jobs._advance(old, self.worker)
        self.assertEqual((self.title(0), self.steps(job)), ('Old title 0', ['ready'] * 3))

    # ---- a step that fails

    def test_a_failed_change_stops_the_ones_after_it(self):
        missing = {'tool': 'update_page_seo', 'arguments': {'path': '/none', 'title': 'Some title'}}
        job = self.finish(self.started('several_calls', {'steps': [missing, self.SEO]}))
        self.assertEqual((job.status, self.title(1)), ('paused', 'Old title 1'))
        self.assertIn('Step 1', job.reason)
        self.ok('start_job', {'job_id': str(job.pk), 'step': 'again'}, token=self.token)
        self.assertEqual(self.finish(job).status, 'paused')
        self.ok('start_job', {'job_id': str(job.pk), 'step': 'skip'}, token=self.token)
        self.assertEqual((self.finish(job).status, self.steps(job), self.title(1)), ('done', ['skipped', 'done'], 'After the redirect'))

    def test_a_page_somebody_changed_meanwhile_is_left_alone(self):
        job = self.started()
        PageSEO.objects.filter(path='p1').update(data={'seoTitle': 'By a person'})
        self.assertEqual((self.finish(job).status, self.steps(job), self.title(1)), ('done', ['done', 'failed', 'done'], 'By a person'))
        self.assertEqual(self.look(job)['summary']['not_changed'][0]['path'], '/p1')

    def test_a_crash_inside_a_change_is_not_called_undone(self):
        job = self.started()
        with mock.patch('mcp_access.capabilities.seo.changes_between', side_effect=RuntimeError), self.assertLogs('mcp', 'ERROR'):
            self.turn(job)
        self.assertEqual((job.status, self.steps(job)[0]), ('paused', 'unclear'))

    # ---- limits

    def test_limits(self):
        for _ in range(jobs.MAX_OPEN):
            self.started()
        made = self.planned()['data']['job_id']
        self.assertIn('running already', self.refused('conflict', 'start_job', {'job_id': made}, token=self.token)['error']['message'])
        with mock.patch.object(jobs, 'MAX_PLANS', 1):
            self.refused('conflict', 'plan_job', {'job': 'change_search_texts', 'options': texts(1)}, token=self.token)
        McpJob.objects.filter(pk=made).update(created_at=timezone.now() - timedelta(hours=25))
        self.refused('conflict', 'start_job', {'job_id': made}, token=self.token)

    def test_it_ends_after_a_day(self):
        job = self.turn(self.started())
        McpJob.objects.update(deadline=timezone.now() - timedelta(seconds=1))
        self.assertEqual((self.turn(job).status, self.title(1)), ('stopped', 'Old title 1'))

    def test_the_limit_per_minute_only_delays_it(self):
        with override_settings(MCP_WRITES_PER_MINUTE=3), mock.patch('mcp_access.gateway.time.time', return_value=time.time()):
            job = self.turn(self.started(), 3)       # planning, starting and one step use up this minute
        self.assertEqual((job.status, self.steps(job)), ('running', ['done', 'ready', 'ready']))
        self.assertGreater(McpJob.objects.get().next_at, timezone.now() + timedelta(seconds=20))
        self.assertEqual(self.finish(job).status, 'done')

    def test_steps_keep_a_pause(self):
        job = self.started()
        jobs.work_once(self.worker)
        self.assertFalse(jobs.work_once(self.worker))
        self.assertEqual(self.steps(job), ['done', 'ready', 'ready'])

    def test_without_a_worker_it_says_so(self):
        McpControl.objects.update(jobs_seen_at=timezone.now() - timedelta(minutes=10))
        made = self.planned()
        self.assertIn(jobs.OFF, made['warnings'])
        self.refused('external_service_unavailable', 'start_job', {'job_id': made['data']['job_id']}, token=self.token)

    def test_the_heartbeat_never_touches_the_switch(self):
        McpControl.objects.update(enabled=False)
        jobs.seen()
        self.assertFalse(McpControl.load().enabled)

    def test_clean_up(self):
        old, new = self.finish(self.started()), self.finish(self.started('several_calls', {'steps': [self.SEO]}))
        McpJob.objects.filter(pk=old.pk).update(finished_at=timezone.now() - timedelta(days=31))
        self.planned()
        McpJob.objects.filter(status='planned').update(created_at=timezone.now() - timedelta(hours=25))
        call_command('mcp_worker', '--once')
        self.assertEqual(list(McpJob.objects.all()), [new])
        self.assertFalse(McpJobStep.objects.filter(job_id=old.pk).exists())
        out = StringIO()
        call_command('mcp', 'status', stdout=out)
        self.assertIn('worker running', out.getvalue())

    # ---- ready jobs

    @override_settings(MCP_EYES_URL='http://eyes.test')
    def test_checking_pages(self):
        fault = {'cut_off': [{'text': 'x'}]}
        answers = {'/': {}, '/p1': fault, '/p2': fault}

        def look(task, path, **more):
            if path == '/p3':
                raise jobs.ToolError('external_service_unavailable', 'It does not answer.')
            return {**SEEN, 'path': path, 'device': more['device'], **answers[path]}
        with mock.patch('mcp_access.eyes.look', look):
            job = self.started('check_pages', {'paths': ['/', '/p1', '/p2', '/p3'], 'devices': ['phone']})
            self.finish(job)
        self.assertEqual((job.status, self.steps(job), job.steps.last().attempts), ('done', ['done'] * 3 + ['failed'], jobs.READ_ATTEMPTS))
        summary = self.look(job)['summary']
        self.assertEqual([f['pages'] for f in summary['faults'] if f['fault'] == 'Text that is cut off'], [['/p1 (phone)', '/p2 (phone)']])
        self.assertEqual(summary['could_not_be_checked'], ['/p3 on a phone'])
        self.assertNotIn('h1', json.dumps(job.steps.first().result))        # only the faults are kept
        self.assertLessEqual(len(self.planned('check_pages', {})['data']['steps']), 24)

    def test_checking_pages_without_the_browser(self):
        self.refused('external_service_unavailable', 'plan_job', {'job': 'check_pages', 'options': {}}, token=self.token)

    def test_the_list_teaches_how_to_plan(self):
        said = self.ok('get_job', token=self.token)['data']
        self.assertLessEqual({'check_pages', 'change_search_texts', 'several_calls'}, {j['job'] for j in said['ready_jobs']})
        self.assertIn('create_redirect', said['tools_for_several_calls'])
        self.assertFalse({'list_pages', 'start_job', 'view_page'} & set(said['tools_for_several_calls']))


@override_settings(**ON)
@skipUnlessDBFeature('has_select_for_update')
class TwoWorkers(JobTools, TransactionTestCase):
    """Real threads on a database with real transactions (PostgreSQL)."""

    def together(self, *work):
        errors, gate = [], threading.Barrier(len(work))

        def run(fn):
            try:
                gate.wait(10)
                fn()
            except Exception as exc:  # shown by the assertion below
                errors.append(exc)
            finally:
                connection.close()
        threads = [threading.Thread(target=run, args=(fn,)) for fn in work]
        [t.start() for t in threads]
        [t.join(60) for t in threads]
        self.assertEqual(errors, [])

    def test_two_workers_never_make_a_call_twice(self):
        made = [self.started('several_calls', {'steps': [{'tool': 'update_page_seo', 'arguments': {'path': f'/p{i}', 'title': f'Job {j} title'}} for i in range(4)]}) for j in range(3)]

        def work():
            me, until = uuid.uuid4(), time.monotonic() + 40
            while time.monotonic() < until and McpJob.objects.filter(status__in=McpJob.OPEN).exists():
                McpJob.objects.filter(status__in=McpJob.OPEN, worker__isnull=True).update(next_at=timezone.now())
                jobs.work_once(me)
        self.together(work, work, work)
        self.assertEqual([McpJob.objects.get(pk=j.pk).status for j in made], ['done'] * 3)
        self.assertEqual(McpCall.objects.filter(tool='update_page_seo').count(), 12)
        self.assertEqual([PageSEO.objects.get(path=f'p{i}').history.count() for i in range(4)], [3] * 4)

    def test_a_cancel_wins_or_loses_but_never_half(self):
        for _ in range(8):
            job = self.started('several_calls', {'steps': [REDIRECT]})
            self.together(lambda: jobs.work_once(self.worker), lambda: jobs.cancel(McpJob.objects.get(pk=job.pk)))
            job.refresh_from_db()
            self.assertEqual(job.status, 'cancelled')
            self.assertFalse(McpApproval.objects.filter(status__in=('pending', 'approved')).exists())

    def test_starts_at_once_keep_the_limit(self):
        made = [self.planned()['data']['job_id'] for _ in range(jobs.MAX_OPEN + 2)]
        self.together(*(lambda pk=pk: self.run_tool('start_job', {'job_id': pk}, token=self.token) for pk in made))
        self.assertEqual(McpJob.objects.filter(status='running').count(), jobs.MAX_OPEN)
