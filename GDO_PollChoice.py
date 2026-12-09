from gdo.base.GDO import GDO
from gdo.base.GDT import GDT
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Object import GDT_Object
from gdo.language.GDT_I18n import GDT_I18n
from gdo.poll.GDO_Poll import GDO_Poll
from gdo.poll.PollI18n import PollI18n


class GDO_PollChoice(PollI18n, GDO):
    I18N_KIND = 'choice'
    I18N_PK = 'pc_id'
    I18N_FIELDS = ('pc_text',)

    def gdo_columns(self) -> list[GDT]:
        return [
            GDT_AutoInc('pc_id'),
            GDT_Object('pc_poll').table(GDO_Poll.table()).not_null().cascade_delete(),
            GDT_I18n('pc_text').maxlen(128),
        ]

    def render_title(self) -> str:
        return self.translated('pc_text')

    def render_percent(self) -> str:
        total = int(self._vals['total_votes'])
        if not total:
            return '0%'
        return str(round(int(self._vals['num_votes']) / total * 100, 1)) + '%'
