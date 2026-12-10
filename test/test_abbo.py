import unittest
from unittest.mock import MagicMock, call, patch

from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.poll.GDO_Poll import GDO_Poll
from gdo.poll.method.abbo import abbo
from gdo.poll.method.announce import announce


class PollSubscriptionTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(Application, 'get_mode', return_value=Mode.render_cli))
        self.method = abbo()
        self.method._env_user = MagicMock()
        self.method._env_channel = None
        self.method.param_val = MagicMock()
        self.method.reply = MagicMock()
        self.method.err = MagicMock()
        self.method.save_config_channel = MagicMock()
        self.method.save_config_user = MagicMock()

    def test_default_and_off_control_private_subscription(self):
        field, = self.method.gdo_parameters()
        self.assertTrue(field.is_positional())
        self.method.param_val.side_effect = [field.get_initial(), 'off']
        self.method.gdo_execute()
        self.method.gdo_execute()
        self.method.save_config_user.assert_called_once_with('refresh_duration', '0')
        self.assertEqual([call('msg_polls', '1'), call('msg_polls', '0')],
                         self.method._env_user.save_setting.call_args_list)
        self.assertEqual([call('msg_poll_abbo_on'), call('msg_poll_abbo_off')], self.method.reply.call_args_list)
        self.method.save_config_channel.assert_not_called()

    def test_only_staff_can_change_the_channel_subscription(self):
        self.method._env_channel = MagicMock()
        self.method._env_user.is_staff.return_value = False
        self.method.gdo_execute()
        self.method.err.assert_called_once_with('err_permissions')
        self.method.save_config_channel.assert_not_called()
        self.method._env_user.is_staff.return_value = True
        self.method.param_val.side_effect = ['8h', 'off']
        with patch('gdo.poll.method.abbo.Time.human_duration', return_value='8h'):
            self.method.gdo_execute()
            self.method.gdo_execute()
        self.assertEqual([call('refresh_duration', '8h'), call('subscribed', '1'), call('subscribed', '0')],
                         self.method.save_config_channel.call_args_list)
        self.method._env_user.save_setting.assert_not_called()

    def test_invalid_interval_does_not_subscribe(self):
        self.method.param_val.return_value = '8h oops'
        self.method.gdo_execute()
        self.method.err.assert_called_once_with('err_poll_abbo_duration')
        self.method._env_user.save_setting.assert_not_called()

    def test_refresh_rounds_are_opt_in_and_follow_poll_cadence(self):
        start = '2026-11-23 12:00:00'
        poll = GDO_Poll().vals({'poll_starts': start, 'poll_remind': '4h'})
        hour = 3600
        with patch.object(Application, 'TIME', poll.utc_timestamp(start) + 4 * hour):
            self.assertFalse(announce.refresh_due(poll, start, 0))
            self.assertTrue(announce.refresh_due(poll, start, hour))
            self.assertFalse(announce.refresh_due(poll, start, 6 * hour))
        with patch.object(Application, 'TIME', poll.utc_timestamp(start) + 8 * hour):
            self.assertTrue(announce.refresh_due(poll, '2026-11-23 16:00:00', 6 * hour))
            self.assertFalse(announce.refresh_due(poll, '2026-11-23 20:00:00', 6 * hour))
