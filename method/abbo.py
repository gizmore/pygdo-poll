import re
from math import isfinite

from gdo.base.Method import Method
from gdo.core.Connector import Connector
from gdo.core.GDT_Bool import GDT_Bool
from gdo.core.GDT_String import GDT_String
from gdo.date.GDT_Duration import GDT_Duration
from gdo.date.Time import Time


class abbo(Method):
    def gdo_connectors(self):
        return Connector.text_connectors()

    def gdo_needs_authentication(self):
        return True

    def gdo_parameters(self):
        return [GDT_String('refresh_duration').initial('0').not_null().maxlen(64).positional()]

    @classmethod
    def gdo_method_config_channel(cls):
        return [GDT_Bool('subscribed').not_null().initial('0'),
                GDT_Duration('refresh_duration').not_null().initial('0')]

    @classmethod
    def gdo_method_config_user(cls):
        return [GDT_Duration('refresh_duration').not_null().initial('0')]

    @staticmethod
    def parse_refresh(raw):
        if raw == '0':
            return 0
        if re.fullmatch(rf'(?:{Time.HUMAN_DURATION_PATTERN.pattern})+', raw):
            seconds = Time.human_to_seconds(raw)
            if isfinite(seconds):
                return seconds
        raise ValueError('invalid reminder interval')

    def gdo_execute(self):
        user = self._env_user
        if not (user.is_authenticated() and user.is_persisted()):
            return self.err('err_permissions')
        if self._env_channel and not user.is_staff():
            return self.err('err_permissions')
        raw = self.param_val('refresh_duration').strip().casefold()
        enabled = raw != 'off'
        try:
            refresh = self.parse_refresh(raw) if enabled else 0
        except ValueError:
            return self.err('err_poll_abbo_duration')
        if self._env_channel:
            if enabled:
                self.save_config_channel('refresh_duration', raw)
            self.save_config_channel('subscribed', '1' if enabled else '0')
        else:
            if enabled:
                self.save_config_user('refresh_duration', raw)
            user.save_setting('msg_polls', '1' if enabled else '0')
        if not enabled:
            return self.reply('msg_poll_abbo_off')
        if refresh:
            return self.reply('msg_poll_abbo_refresh', (Time.human_duration(refresh),))
        return self.reply('msg_poll_abbo_on')
