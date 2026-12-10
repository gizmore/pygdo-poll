from functools import cache
from html import escape
from math import ceil

from gdo.base.Application import Application
from gdo.base.GDT import GDT
from gdo.base.Logger import Logger
from gdo.base.Message import Message
from gdo.base.Method import Method
from gdo.base.Render import Mode
from gdo.base.Trans import Trans
from gdo.core.GDO_Channel import GDO_Channel
from gdo.core.GDO_Permission import GDO_Permission
from gdo.core.GDO_User import GDO_User
from gdo.core.GDT_Object import GDT_Object
from gdo.date.Time import Time
from gdo.poll.GDO_Poll import GDO_Poll
from gdo.poll.method.abbo import abbo


class announce(Method):

    @classmethod
    def gdo_trigger(cls) -> str:
        return 'poll.announce'

    def gdo_method_hidden(self) -> bool:
        return True

    def gdo_user_permission(self) -> str:
        # Arbitrary users must not be able to rebroadcast polls.
        return GDO_Permission.CRONJOB

    def gdo_parameters(self) -> list[GDT]:
        return [
            GDT_Object('id').table(GDO_Poll.table()).not_null(),
        ]

    def get_poll(self) -> GDO_Poll:
        return self.param_value('id')

    @staticmethod
    def announcement_html(language, title, choices, example, server, channel=None, *, time_left=None):
        key = 'msg_poll_reminder' if time_left is not None else 'msg_poll_announce'
        with Trans.message_context(server, channel):
            template = Trans.tiso2(language, key).replace('$t$', escape(Trans.TRIGGER.get(), quote=False))
            template = Trans.replace_output(template, Mode.render_html)
        # Interpret the translation's markup, not markup in poll titles or choices.
        fields = (title, time_left, choices, example) if time_left is not None else (title, choices, example)
        return template % tuple(escape(text, quote=False) for text in fields)

    @staticmethod
    def refresh_due(poll, previous, refresh):
        if not refresh or refresh <= 0:
            return False
        interval = max(1, poll.gdo_value('poll_remind'))
        # Keep the staff-defined poll cadence: subscriber intervals round up
        # to whole poll rounds and do not send catch-up messages.
        cadence = ceil(refresh / interval) * interval
        last = poll.utc_timestamp(previous)
        starts = poll.gdo_val('poll_starts') or poll.gdo_val('poll_created')
        origin = min(poll.utc_timestamp(starts), last) if starts else last
        return (Application.TIME - origin) // cadence > (last - origin) // cadence

    async def gdo_execute(self) -> GDT:
        if Application.IS_DOG or Application.is_unit_test():
            poll = self.get_poll()
            expires = poll.gdo_val('poll_expires')
            previous = poll.gdo_val('poll_broadcasted') if expires else None
            remaining = None
            if previous:
                remaining = poll.utc_timestamp(expires) - Application.TIME
                if remaining <= 0 or poll.gdo_val('poll_closed'):
                    return self.empty()
            choices = poll.get_choices()

            @cache
            def content(language):
                with Trans(language):
                    labels = ', '.join(
                        f'{i}) {choice.render_title()}' for i, choice in enumerate(choices, 1))
                    time_left = Time.human_duration(remaining, with_millis=False) if remaining is not None else None
                    return poll.render_title(), labels, time_left

            example = '<choice_id> [<choice_id> ...]' if poll.is_multiple_choice() else '<choice_id>'
            subscription = abbo()
            for channel in GDO_Channel.with_setting(subscription, 'subscribed', '1', '0'):
                try:
                    if previous and not self.refresh_due(poll, previous,
                            subscription.env_channel(channel).get_config_channel_value('refresh_duration')):
                        continue
                    language = channel.get_lang_iso()
                    title, labels, time_left = content(language)
                    text = self.announcement_html(language, title, labels, example, channel.get_server(),
                                                  channel, time_left=time_left)
                    await channel.send(text, Mode.render_html)
                except Exception as error:
                    Logger.error(f'Poll announcement channel delivery failed ({type(error).__name__}).')
            for user in GDO_User.table().with_settings_result([('msg_polls', '=', '1')]):
                try:
                    if previous and not self.refresh_due(poll, previous,
                            subscription.env_user(user).get_config_user_value('refresh_duration')):
                        continue
                    language = user.get_lang_iso()
                    title, labels, time_left = content(language)
                    server = user.get_server()
                    text = self.announcement_html(language, title, labels, example, server, time_left=time_left)
                    message = Message(text, Mode.render_html).env_user(user, True).env_server(server).env_channel(None)
                    await server.get_connector().send_to_user(message.result(text, Mode.render_html))
                except Exception as error:
                    Logger.error(f'Poll announcement user delivery failed ({type(error).__name__}).')
        return self.empty()
