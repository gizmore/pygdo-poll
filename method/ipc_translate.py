from gdo.base.Application import Application
from gdo.base.Method import Method
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_UInt import GDT_UInt
from gdo.poll.GDO_Poll import GDO_Poll
from gdo.poll.GDO_PollChoice import GDO_PollChoice


class ipc_translate(Method):
    @classmethod
    def gdo_trigger(cls):
        return ''

    def gdo_method_hidden(self):
        return True

    def gdo_transactional(self):
        return False

    def gdo_parameters(self):
        return [
            GDT_String('kind').ascii().maxlen(6).not_null().positional(),
            GDT_UInt('row_id').min(1).not_null().positional(),
            GDT_String('fields').ascii().maxlen(64).not_null().positional(),
            GDT_String('revisions').ascii().maxlen(129).not_null().positional(),
        ]

    async def gdo_execute(self):
        if Application.IS_DOG and self._env_user.is_system():
            model = {'poll': GDO_Poll, 'choice': GDO_PollChoice}.get(self.param_val('kind'))
            if model:
                await model.translate_revision(
                    self.param_val('row_id'), self.param_val('fields').split(','), self.param_val('revisions').split(','))
        return self.empty()
