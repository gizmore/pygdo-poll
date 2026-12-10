import tomllib
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from gdo.base.Application import Application
from gdo.base.Render import Mode, Render
from gdo.base.Trans import Trans
from gdo.poll.GDO_Poll import GDO_Poll
from gdo.poll.module_poll import module_poll
from gdo.poll.method.vote_cli import vote_cli


class PollQueueTimerTest(unittest.TestCase):
    def test_active_poll_keeps_queue_unchanged(self):
        module = module_poll()
        with patch('gdo.poll.module_poll.Application.db') as db, \
             patch('gdo.poll.module_poll.GDO_Poll.active_poll', return_value=MagicMock()):
            module.start_next_poll_if_idle()
        db.return_value.query.assert_not_called()
        db.return_value.commit.assert_called_once()

    def test_idle_moves_queue_preserving_durations(self):
        module = module_poll()
        queued = MagicMock()
        queued.gdo_val.return_value = '2026-11-20 20:00:00'
        from gdo.poll.GDO_Poll import GDO_Poll
        with patch('gdo.poll.module_poll.Application.db') as db, \
             patch('gdo.poll.module_poll.Time.get_date', return_value='2026-11-20 19:00:00'), \
             patch('gdo.poll.module_poll.GDO_Poll') as model:
            model.active_poll.return_value = None
            model.utc_timestamp.side_effect = GDO_Poll.utc_timestamp
            model.table.return_value.select.return_value.where.return_value.order.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object.return_value = queued
            module.start_next_poll_if_idle()
        query = db.return_value.query.call_args.args[0]
        self.assertIn('poll_starts = DATE_SUB(poll_starts, INTERVAL 3600 SECOND)', query)
        self.assertIn('poll_expires = DATE_SUB(poll_expires, INTERVAL 3600 SECOND)', query)
        db.return_value.commit.assert_called_once()

    def test_vote_uses_requested_trigger(self):
        self.assertEqual('poll', vote_cli.gdo_trigger())

    def test_reminder_default_does_not_consume_cli_choices(self):
        field = GDO_Poll.reminder_field()
        self.assertEqual('4h', field.get_val())
        self.assertEqual(4 * 3600, field.get_value())
        self.assertFalse(field.is_positional())


class PollAnnouncementTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        language_file = Path(__file__).resolve().parents[1] / 'lang' / 'poll_en.toml'
        with language_file.open('rb') as file:
            self.enterContext(patch.dict(Trans.EN, tomllib.load(file)))

    async def test_open_poll_is_announced_again_only_when_due(self):
        from gdo.base.IPC import IPC

        module = module_poll()
        module.start_next_poll_if_idle = MagicMock()
        module.announce_ended_polls = AsyncMock()
        poll = GDO_Poll().vals({'poll_id': '42', 'poll_remind': '4h'})
        ticks = ['2026-11-23 12:00:00', '2026-11-23 15:59:59',
                 '2026-11-23 16:00:00', '2026-11-23 20:00:00']
        with patch.object(Application, 'IS_DOG', True), \
             patch('gdo.poll.module_poll.Time.get_date', side_effect=ticks), \
             patch.object(GDO_Poll, 'table') as table, \
             patch.object(poll, 'save_val', side_effect=lambda key, val: poll._vals.update({key: val})) as save, \
             patch.object(IPC, 'execute_dog_event', new_callable=AsyncMock) as send:
            query = table.return_value.select.return_value
            query.where.return_value.order.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object.side_effect = [poll, poll, poll, None]
            for expected_count in [1, 1, 2, 2]:
                await module.announce_active_poll()
                self.assertEqual(expected_count, send.await_count)
            self.assertIn(f"poll_expires > '{ticks[-1]}' AND poll_closed IS NULL", query.where.call_args.args[0])
            self.assertEqual([('poll_broadcasted', ticks[0]), ('poll_broadcasted', ticks[2])],
                             [call.args for call in save.call_args_list])

    async def test_failed_delivery_does_not_repeat_poll_or_skip_other_recipients(self):
        from gdo.poll.method.announce import announce
        from gdo.base.IPC import IPC

        method = announce.__new__(announce)
        poll = MagicMock()
        poll.gdo_val.return_value = None
        poll.get_choices.return_value = []
        poll.render_title.return_value = 'Question'
        poll.is_multiple_choice.return_value = False
        method.get_poll = MagicMock(return_value=poll)
        method.empty = MagicMock()
        channels = [MagicMock() for _ in range(3)]
        for channel in channels:
            channel.get_trigger.return_value = '$'
            channel.get_lang_iso.return_value = 'en'
            channel.send = AsyncMock()
        channels[1].send.side_effect = RuntimeError('secret token')
        users = [MagicMock(), MagicMock()]
        for user in users:
            user.get_lang_iso.return_value = 'en'
            user.get_server.return_value.get_trigger.return_value = '$'
            user.get_server.return_value.get_connector.return_value.send_to_user = AsyncMock()
        users[0].get_server().get_connector().send_to_user.side_effect = RuntimeError('secret token')
        module = module_poll()
        module.start_next_poll_if_idle = MagicMock()
        module.announce_ended_polls = AsyncMock()

        async def broadcast(*args):
            await method.gdo_execute()

        with patch('gdo.poll.module_poll.Application.IS_DOG', True), \
             patch('gdo.poll.module_poll.Time.get_date', return_value='2026-11-23 12:00:00'), \
             patch('gdo.poll.module_poll.GDO_Poll') as model, \
             patch.object(IPC, 'execute_dog_event', side_effect=broadcast), \
             patch('gdo.poll.method.announce.GDO_Channel.with_setting', return_value=channels), \
             patch('gdo.poll.method.announce.GDO_User') as user_model, \
             patch('gdo.core.GDO_Session.GDO_Session.for_user'), \
             patch('gdo.poll.method.announce.Logger.error') as log:
            user_model.table.return_value.with_settings_result.return_value = users
            fetch = model.table.return_value.select.return_value.where.return_value.order.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object
            fetch.side_effect = [poll, None]
            await module.announce_active_poll()
            await module.announce_active_poll()

        poll.save_val.assert_called_once_with('poll_broadcasted', '2026-11-23 12:00:00')
        for channel in channels:
            channel.send.assert_awaited_once()
        for user in users:
            user.get_server().get_connector().send_to_user.assert_awaited_once()
        self.assertEqual(2, log.call_count)
        self.assertNotIn('secret token', str(log.call_args_list))

    def test_announcement_is_protected_and_channel_is_opt_in(self):
        from gdo.core.GDO_Permission import GDO_Permission
        from gdo.poll.method.abbo import abbo
        from gdo.poll.method.announce import announce
        self.assertEqual('poll.announce', announce.gdo_trigger())
        method = announce.__new__(announce)
        self.assertEqual(GDO_Permission.CRONJOB, method.gdo_user_permission())
        self.assertTrue(method.gdo_method_hidden())
        with patch('gdo.base.Application.Application.get_mode', return_value=None):
            self.assertEqual('0', abbo.gdo_method_config_channel()[0]._initial)

    async def test_announcement_uses_channel_trigger_and_multiple_choice_example(self):
        from gdo.poll.method.announce import announce
        method = announce.__new__(announce)
        poll = MagicMock()
        poll.gdo_val.return_value = None
        poll.render_title.return_value = 'Question'
        poll.is_multiple_choice.return_value = True
        poll.get_choices.return_value = [MagicMock(), MagicMock()]
        poll.get_choices.return_value[0].render_title.return_value = 'Yes'
        poll.get_choices.return_value[1].render_title.return_value = 'No'
        method.get_poll = MagicMock(return_value=poll)
        method.empty = MagicMock()
        channel = MagicMock()
        channel.get_trigger.return_value = '.'
        channel.get_lang_iso.return_value = 'en'
        channel.send = AsyncMock()
        german = MagicMock()
        german.get_trigger.return_value = '$'
        german.get_lang_iso.return_value = 'de'
        german.send = AsyncMock()
        poll.render_title.side_effect = lambda: 'Frage' if Application.get_lang_iso() == 'de' else 'Question'
        poll.get_choices.return_value[0].render_title.side_effect = lambda: 'Ja' if Application.get_lang_iso() == 'de' else 'Yes'
        poll.get_choices.return_value[1].render_title.side_effect = lambda: 'Nein' if Application.get_lang_iso() == 'de' else 'No'
        with patch('gdo.poll.method.announce.Application.IS_DOG', True), \
             patch('gdo.poll.method.announce.GDO_Channel.with_setting', return_value=[channel, german]), \
             patch('gdo.poll.method.announce.GDO_User') as users:
            users.table.return_value.with_settings_result.return_value = []
            await method.gdo_execute()
        channel.send.assert_awaited_once_with(
            'New Global Poll: Question. Choices: 1) Yes, 2) No. To vote, e.g.: '
            '<b>.poll &lt;choice_id&gt; [&lt;choice_id&gt; ...]</b>.', Mode.render_html)
        german.send.assert_awaited_once_with(
            'New Global Poll: Frage. Choices: 1) Ja, 2) Nein. To vote, e.g.: '
            '<b>$poll &lt;choice_id&gt; [&lt;choice_id&gt; ...]</b>.', Mode.render_html)

    async def test_reminder_uses_localized_choices_and_time_left_and_skips_expired_polls(self):
        from gdo.poll.method.announce import announce

        method = announce.__new__(announce)
        expires = '2026-11-24 04:00:00'
        poll = GDO_Poll().vals({'poll_expires': expires, 'poll_broadcasted': '2026-11-23 12:00:00',
                               'poll_starts': '2026-11-23 12:00:00', 'poll_remind': '4h'})
        method.get_poll = MagicMock(return_value=poll)
        method.empty = MagicMock()
        channel = MagicMock(get_trigger=MagicMock(return_value='!'),
                            get_lang_iso=MagicMock(return_value='de'), send=AsyncMock())
        english = MagicMock(get_trigger=MagicMock(return_value='.'),
                            get_lang_iso=MagicMock(return_value='en'), send=AsyncMock())
        no_reminders = MagicMock(send=AsyncMock())
        yes, no = MagicMock(), MagicMock()
        yes.render_title.side_effect = lambda: 'Ja & gern' if Application.get_lang_iso() == 'de' else 'Yes & gladly'
        no.render_title.side_effect = lambda: 'Nein' if Application.get_lang_iso() == 'de' else 'No'
        end = poll.utc_timestamp(expires)
        german = Path(__file__).resolve().parents[1] / 'lang' / 'poll_de.toml'
        with german.open('rb') as file:
            translations = tomllib.load(file)
        with patch.dict(Trans.CACHE, {'de': translations}), patch.dict(Trans.EN, {'tu_h': 'h'}), \
             patch.object(poll, 'render_title', return_value='<Frage>'), \
             patch.object(poll, 'is_multiple_choice', return_value=False), \
             patch.object(poll, 'get_choices', return_value=[yes, no]) as choices, \
             patch.object(Application, 'IS_DOG', True), patch.object(Application, 'TIME', end - 12 * 3600), \
             patch('gdo.poll.method.announce.abbo') as subscription, \
             patch('gdo.poll.method.announce.GDO_Channel.with_setting',
                   return_value=[channel, english, no_reminders]) as subscribed, \
             patch('gdo.poll.method.announce.GDO_User') as users:
            users.table.return_value.with_settings_result.return_value = []
            subscription.return_value.env_channel.side_effect = lambda dest: MagicMock(
                get_config_channel_value=MagicMock(return_value=0 if dest is no_reminders else 4 * 3600))
            await method.gdo_execute()
            with patch.object(Application, 'TIME', end):
                await method.gdo_execute()
        choices.assert_called_once()
        subscribed.assert_called_once_with(subscription.return_value, 'subscribed', '1', '0')
        no_reminders.send.assert_not_awaited()
        channel.send.assert_awaited_once_with(
            'Erinnerung: Umfrage: &lt;Frage&gt;. Noch 12h. Antwortmöglichkeiten: 1) Ja &amp; gern, 2) Nein. '
            'Stimme ab, z. B. mit <b>!poll &lt;choice_id&gt;</b>.',
            Mode.render_html)
        english.send.assert_awaited_once_with(
            'Poll reminder: &lt;Frage&gt;. 12h left. Choices: 1) Yes &amp; gladly, 2) No. '
            'To vote, e.g.: <b>.poll &lt;choice_id&gt;</b>.',
            Mode.render_html)

    def test_vote_hint_survives_connector_rendering_without_interpreting_poll_text(self):
        from gdo.poll.method.announce import announce
        server = MagicMock()
        server.get_trigger.return_value = '!'
        text = announce.announcement_html('en', '<Test> **raw** $t$', '1) A & B', '<choice_id>', server)
        self.assertIn('&lt;Test&gt; **raw** $t$', text)
        self.assertIn('\x02!poll <choice_id>\x02', Render.convert_text(text, Mode.render_html, Mode.render_irc))
        self.assertIn('<b>!poll &lt;choice_id&gt;</b>', Render.convert_text(text, Mode.render_html, Mode.render_telegram))
