from unittest import TestCase
from unittest.mock import patch

from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.core.GDT_Text import GDT_Text
from gdo.language.GDT_I18n import GDT_I18n
from gdo.poll.GDO_Poll import GDO_Poll
from gdo.poll.GDO_PollChoice import GDO_PollChoice
from gdo.poll.module_poll import module_poll
from gdo.ui.GDT_Title import GDT_Title


class PollI18nWritesTest(TestCase):
    def test_title_and_description_use_existing_language_table(self):
        self.enterContext(patch.object(Application, 'get_mode', return_value=Mode.render_html))
        Cache.init()
        self.assertIn('language', module_poll().gdo_dependencies())
        self.assertEqual(['translate'], module_poll().gdo_friendencies())
        fields = {field.get_name(): field for field in GDO_Poll().gdo_columns()}
        for field in ('poll_title', 'poll_descr'):
            self.assertIsInstance(fields[field], GDT_I18n)
        originals = (GDT_Title('poll_title').maxlen(192).not_null(), GDT_Text('poll_descr').label('description'))
        for field in originals:
            self.assertEqual(field.gdo_column_define(), fields[field.get_name()].gdo_column_define())

    def test_creation_registers_original_and_queues_nonempty_fields_together(self):
        poll = GDO_Poll().vals({'poll_title': 'Tee?', 'poll_descr': ''})
        with (patch.object(poll, 'translation_fields', return_value=('poll_title', 'poll_descr')),
              patch.object(poll, 'remember_translation_source', side_effect=['de', None]) as remember,
              patch.object(poll, 'translation_table_id', return_value='12'),
              patch.object(poll, 'translation_object_key', return_value='["3"]'),
              patch.object(poll, 'queue_created_translations') as queue,
              patch.object(Application, 'get_lang_iso', return_value='de')):
            poll.gdo_after_create(poll)
        self.assertEqual([('poll_title', 'Tee?', 'de'), ('poll_descr', '', 'de')],
                         [call.args for call in remember.call_args_list])
        queue.assert_called_once_with([('12', '["3"]', 'poll_title', poll.translation_revision('Tee?'))])

    def test_only_text_changes_invalidate_existing_translations(self):
        choice = GDO_PollChoice().vals({'pc_text': 'Ja'})
        previous = GDO_PollChoice().vals({'pc_text': 'Ja'})
        with (patch.object(choice, 'translation_fields', return_value=('pc_text',)),
              patch.object(choice, 'translation_owner', return_value=previous) as lookup,
              patch.object(choice, 'remember_translation_source') as remember,
              patch.object(Application, 'get_lang_iso', return_value='en')):
            choice.set_val('pc_poll', '4')
            choice.gdo_before_update(choice)
            choice.gdo_after_update(choice)
            lookup.assert_not_called()
            choice.set_val('pc_text', 'Yes').set_val('pc_text', 'Ja')
            choice.gdo_before_update(choice)
            choice.gdo_after_update(choice)
            remember.assert_not_called()
            choice.set_val('pc_text', 'Nein')
            choice.gdo_before_update(choice)
            choice.gdo_after_update(choice)
            remember.assert_called_once_with('pc_text', 'Nein', 'en', invalidate=True)

    def test_display_uses_stored_translation_and_falls_back_to_original(self):
        choice = GDO_PollChoice().vals({'pc_text': 'Ja'})
        with patch.object(choice, 'translations', side_effect=[{'pc_text': 'Yes'}, {}]):
            self.assertEqual('Yes', choice.render_title())
            self.assertEqual('Ja', choice.render_title())

    def test_description_keeps_line_breaks_and_escapes_markup(self):
        poll = GDO_Poll().vals({'poll_descr': 'Original\nSecond line'})
        with patch.object(poll, 'translations', return_value={'poll_descr': 'Frage <3\nZweite Zeile'}):
            self.assertEqual('Frage &lt;3<br>\nZweite Zeile', poll.render_descr())
            self.assertEqual('Frage &lt;3<br>\nZweite Zeile', poll.render_descr(Mode.render_mail))
            self.assertEqual('Frage <3\nZweite Zeile', poll.render_descr(Mode.render_txt))
        with patch.object(poll, 'translations', return_value={}):
            self.assertEqual('Original<br>\nSecond line', poll.render_descr())
