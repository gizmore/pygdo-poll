from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch

from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.core.GDT_Text import GDT_Text
from gdo.language.GDT_I18n import GDT_I18n
from gdo.poll.GDO_Poll import GDO_Poll
from gdo.poll.GDO_PollChoice import GDO_PollChoice
from gdo.poll.method.ipc_translate import ipc_translate
from gdo.poll.module_poll import module_poll
from gdo.translate.GTranslate import Translation
from gdo.ui.GDT_Title import GDT_Title


class PollI18nWritesTest(TestCase):
    def test_title_and_description_use_existing_language_table(self):
        self.enterContext(patch.object(Application, 'get_mode', return_value=Mode.render_html))
        Cache.init()
        self.assertIn('language', module_poll().gdo_dependencies())
        self.assertEqual(['translate'], module_poll().gdo_friendencies())
        fields = {field.get_name(): field for field in GDO_Poll().gdo_columns()}
        for field in GDO_Poll.I18N_FIELDS:
            self.assertIsInstance(fields[field], GDT_I18n)
        originals = (GDT_Title('poll_title').maxlen(192).not_null(), GDT_Text('poll_descr').label('description'))
        for field in originals:
            self.assertEqual(field.gdo_column_define(), fields[field.get_name()].gdo_column_define())

    def test_created_text_queues_after_commit_without_blank_fields(self):
        poll = GDO_Poll().vals({'poll_title': 'Tee?', 'poll_descr': ''})
        with patch.object(poll, 'get_id', return_value='3'), \
             patch.object(poll, 'enqueue_translation') as send, \
             patch.object(Application, 'transaction_depth', return_value=1), \
             patch.object(Application, 'defer_after_commit') as defer:
            poll.gdo_after_create(poll)
            send.assert_not_called()
            callback, args = defer.call_args.args
            callback(args)
        send.assert_called_once_with(('poll', '3', 'poll_title', poll.translation_revision('Tee?')))

    def test_only_text_changes_invalidate_existing_translations(self):
        choice = GDO_PollChoice().vals({'pc_text': 'Ja'})
        previous = GDO_PollChoice().vals({'pc_text': 'Ja'})
        with patch.object(choice, 'queue_translations') as enqueue, \
             patch.object(choice, 'get_id', return_value='7'), \
             patch.object(choice, 'translation_row', return_value=previous) as lookup, \
             patch.object(choice, 'translation_table_id', return_value='11'), \
             patch.object(choice, 'translation_object_key', return_value='["7"]'), \
             patch('gdo.poll.PollI18n.GDO_I18n.table') as table:
            choice.set_val('pc_poll', '4')
            choice.gdo_before_update(choice)
            choice.gdo_after_update(choice)
            lookup.assert_not_called()
            choice.set_val('pc_text', 'Yes').set_val('pc_text', 'Ja')
            choice.gdo_before_update(choice)
            choice.gdo_after_update(choice)
            enqueue.assert_not_called()
            table.assert_not_called()
            choice.set_val('pc_text', 'Nein')
            choice.gdo_before_update(choice)
            choice.gdo_after_update(choice)
            enqueue.assert_called_once_with(('pc_text',))
            table.return_value.delete_by_vals.assert_called_once_with({
                'i18n_table': '11', 'i18n_object': '["7"]', 'i18n_field': 'pc_text',
            })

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

    def test_stale_field_does_not_replace_current_translation(self):
        source = {'poll_title': 'Old', 'poll_descr': 'Still current'}
        row = Mock()
        row.translation_source.return_value = {'poll_title': 'Edited', 'poll_descr': 'Still current'}
        with patch.object(GDO_Poll, 'translation_row', return_value=row) as lookup, \
             patch.object(module_poll, 'invalidate_sidebar') as sidebar, \
             patch.object(Application, 'db') as db:
            self.assertTrue(GDO_Poll.store_translations('3', source, 'de', [
                Translation('Alt', 'en'), Translation('Noch aktuell', 'en'),
            ]))
        lookup.assert_called_once_with('3', lock=True)
        row.set_translation.assert_called_once_with('poll_descr', 'de', 'Noch aktuell', overwrite=False)
        db.return_value.commit.assert_called_once_with()
        sidebar.assert_not_called()


class PollI18nWorkerTest(IsolatedAsyncioTestCase):
    async def test_worker_translates_only_the_current_fields_for_supported_languages(self):
        row = Mock()
        row.gdo_val.side_effect = {'poll_title': 'Edited', 'poll_descr': 'Still current'}.get
        language = Mock()
        language.get_id.return_value = 'de'
        translated = [Translation('Noch aktuell', 'en')]
        fields = ['poll_title', 'poll_descr']
        revisions = [GDO_Poll.translation_revision(text) for text in ['Old', 'Still current']]
        with patch('gdo.poll.PollI18n.module_enabled', return_value=True), \
             patch('gdo.translate.module_translate.module_translate.instance') as provider, \
             patch('gdo.poll.PollI18n.GDO_Language.table') as language_table, \
             patch.object(GDO_Poll, 'translation_row', return_value=row), \
             patch.object(GDO_Poll, 'store_translations', return_value=True) as store, \
             patch('gdo.translate.GTranslate.GTranslate.translate_many', new_callable=AsyncMock) as translate:
            provider.return_value.cfg_google_api_key.return_value = 'test'
            query = language_table.return_value.select.return_value
            query.where.return_value.nocache.return_value.exec.return_value = [language]
            translate.return_value = translated
            await GDO_Poll.translate_revision('3', fields, revisions)
            query.where.assert_called_once_with('lang_supported=1')
        (args, kwargs), = translate.await_args_list
        self.assertEqual(['Still current'], list(args[0]))
        self.assertEqual({'target': 'de', 'api_key': 'test'}, kwargs)
        store.assert_called_once_with('3', {'poll_descr': 'Still current'}, 'de', translated)

    async def test_translation_method_does_not_accept_ordinary_users(self):
        method = ipc_translate.__new__(ipc_translate)
        method._env_user = Mock(is_system=Mock(return_value=False))
        with patch.object(Application, 'IS_DOG', True), \
             patch.object(method, 'param_val') as parameter, patch.object(method, 'empty'):
            await method.gdo_execute()
        parameter.assert_not_called()
