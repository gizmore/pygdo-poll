from functools import cache
from html import escape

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
from gdo.core.GDT_Bool import GDT_Bool
from gdo.core.GDT_Object import GDT_Object
from gdo.poll.GDO_Poll import GDO_Poll


class announce(Method):

    @classmethod
    def gdo_trigger(cls) -> str:
        return 'poll.announce'

    def gdo_method_hidden(self) -> bool:
        return True

    def gdo_user_permission(self) -> str:
        # The trigger must be registered for channel configuration, but
        # arbitrary users must not be able to rebroadcast polls.
        return GDO_Permission.CRONJOB

    def gdo_parameters(self) -> list[GDT]:
        return [
            GDT_Object('id').table(GDO_Poll.table()).not_null(),
        ]

    @classmethod
    def gdo_method_config_channel(cls) -> list[GDT]:
        return [
            GDT_Bool('subscribed').initial('1').not_null(),
        ]

    def get_poll(self) -> GDO_Poll:
        return self.param_value('id')

    @staticmethod
    def announcement_html(language, title, choices, example, server, channel=None):
        with Trans.message_context(server, channel):
            template = Trans.tiso2(language, 'msg_poll_announce').replace('$t$', escape(Trans.TRIGGER.get(), quote=False))
            template = Trans.replace_output(template, Mode.render_html)
        # Interpret the translation's markup, not markup in poll titles or choices.
        return template % tuple(escape(text, quote=False) for text in (title, choices, example))

    async def gdo_execute(self) -> GDT:
        if Application.IS_DOG or Application.is_unit_test():
            poll = self.get_poll()
            choices = poll.get_choices()

            @cache
            def content(language):
                with Trans(language):
                    return poll.render_title(), ', '.join(
                        f'{i}) {choice.render_title()}' for i, choice in enumerate(choices, 1))

            example = '<choice_id> [<choice_id> ...]' if poll.is_multiple_choice() else '<choice_id>'
            for channel in GDO_Channel.with_setting(self, 'subscribed', '1', '1'):
                try:
                    language = channel.get_lang_iso()
                    title, answers = content(language)
                    text = self.announcement_html(language, title, answers, example, channel.get_server(), channel)
                    await channel.send(text, Mode.render_html)
                except Exception as error:
                    Logger.error(f'Poll announcement channel delivery failed ({type(error).__name__}).')
            for user in GDO_User.table().with_settings_result([('msg_polls', '=', '1')]):
                try:
                    language = user.get_lang_iso()
                    title, answers = content(language)
                    server = user.get_server()
                    text = self.announcement_html(language, title, answers, example, server)
                    message = Message(text, Mode.render_html).env_user(user, True).env_server(server).env_channel(None)
                    await server.get_connector().send_to_user(message.result(text, Mode.render_html))
                except Exception as error:
                    Logger.error(f'Poll announcement user delivery failed ({type(error).__name__}).')
        return self.empty()
