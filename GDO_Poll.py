from datetime import datetime, timezone

from gdo.base.GDT import GDT
from gdo.base.GDO import GDO
from gdo.base.Render import Mode
from gdo.base.Util import html
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Bool import GDT_Bool
from gdo.core.GDT_Creator import GDT_Creator
from gdo.core.GDT_Text import GDT_Text
from gdo.core.GDT_UInt import GDT_UInt
from gdo.date.GDT_Created import GDT_Created
from gdo.date.GDT_Duration import GDT_Duration
from gdo.date.GDT_Timestamp import GDT_Timestamp
from gdo.language.GDT_I18n import GDT_I18nText
from gdo.poll.GDT_PollTitle import GDT_PollTitle
from gdo.poll.PollI18n import PollI18n
from gdo.ui.GDT_Card import GDT_Card
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from gdo.poll.GDO_PollChoice import GDO_PollChoice


class GDO_Poll(PollI18n, GDO):
    I18N_KIND = 'poll'
    I18N_PK = 'poll_id'
    I18N_FIELDS = ('poll_title', 'poll_descr')

    @staticmethod
    def reminder_field() -> GDT_Duration:
        return GDT_Duration('poll_remind').not_null().initial('4h').min(60).tooltip('tt_poll_remind')

    @classmethod
    def active_poll(cls):
        from gdo.date.Time import Time
        now = Time.get_date()
        return (cls.table().select().where(
            f"poll_closed IS NULL AND (poll_starts IS NULL OR poll_starts <= '{now}') "
            f"AND (poll_expires IS NULL OR poll_expires > '{now}')")
                .order('poll_id ASC').first().nocache().exec().fetch_object())

    def gdo_columns(self) -> list[GDT]:
        return [
            GDT_AutoInc('poll_id'),
            GDT_PollTitle('poll_title').maxlen(192).not_null(),
            GDT_I18nText('poll_descr').label('description'),
            GDT_UInt('poll_min_answers').bytes(1).not_null().initial('1'),
            GDT_UInt('poll_max_answers').bytes(1).not_null().initial('1'),
            GDT_Timestamp('poll_announced'),
            GDT_Timestamp('poll_broadcasted'),
            self.reminder_field(),
            GDT_Bool('poll_end_pending').not_null().initial('0'),
            GDT_Timestamp('poll_closed'),
            GDT_Timestamp('poll_starts'),
            GDT_Timestamp('poll_expires'),
            GDT_Creator('poll_creator'),
            GDT_Created('poll_created'),
        ]

    def get_descr_column(self) -> GDT_Text:
        return GDT_Text.column(self, 'poll_descr')

    def render_title(self) -> str:
        return self.translated('poll_title')

    def render_descr(self, mode: Mode=Mode.render_html, *, translations=None) -> str:
        text = self.translated('poll_descr', translations=translations) or ''
        if mode.is_html():
            return '<br>\n'.join(html(line, mode) for line in text.splitlines())
        return text

    def get_choices(self) -> list['GDO_PollChoice']:
        from gdo.poll.GDO_PollChoice import GDO_PollChoice
        query = GDO_PollChoice.table().select()
        if self.is_closed():
            query.select("(SELECT COUNT(*) FROM gdo_pollvote WHERE pv_choice=pc_id) num_votes")
            query.select(f"(SELECT COUNT(*) FROM gdo_pollvote JOIN gdo_pollchoice ON pc_id=pv_choice WHERE pc_poll={self.get_id()}) total_votes")
            query.select(f"(SELECT COUNT(DISTINCT pv_user) FROM gdo_pollvote JOIN gdo_pollchoice ON pc_id=pv_choice WHERE pc_poll={self.get_id()}) total_voters")
        return query.where(f"pc_poll={self.get_id()}").order('pc_id ASC').nocache().exec().fetch_all()

    def get_min_choices(self) -> int:
        return self.gdo_value('poll_min_answers')

    def get_max_choices(self) -> int:
        return self.gdo_value('poll_max_answers')

    def is_multiple_choice(self) -> bool:
        return self.get_max_choices() > 1

    def is_closed(self) -> bool:
        from gdo.base.Application import Application
        expires = self.gdo_val('poll_expires')
        return bool(self.gdo_val('poll_closed') or (expires and self.utc_timestamp(expires) <= Application.TIME))

    @staticmethod
    def utc_timestamp(value: str) -> float:
        return datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp()

    def announcement_due(self, now: str) -> bool:
        last = self.gdo_val('poll_broadcasted')
        return not last or self.utc_timestamp(now) - self.utc_timestamp(last) >= self.gdo_value('poll_remind')

    def is_active(self) -> bool:
        from gdo.base.Application import Application
        starts = self.gdo_val('poll_starts')
        return not self.is_closed() and (not starts or self.utc_timestamp(starts) <= Application.TIME)

    def get_card(self):
        from gdo.message.GDT_HTML import GDT_HTML
        from gdo.poll.GDT_PollOutcome import GDT_PollOutcome
        from gdo.base.util.href import href
        from gdo.ui.GDT_Link import GDT_Link
        card = GDT_Card().gdo(self)
        card.creator_header()
        texts = self.translations()
        card.get_content().add_field(self.column('poll_title').copy_as().val(
            self.translated('poll_title', translations=texts)))
        if description := self.render_descr(translations=texts):
            card.get_content().add_field(GDT_HTML().html(f'<p>{description}</p>'))
        card.get_content().add_field(GDT_PollOutcome('poll_outcome').label('outcome').gdo(self))
        card.get_footer().add_field(
            GDT_Link().href(href('poll', 'vote', f'&poll={self.get_id()}')).text('mt_poll_vote'))
        return card
