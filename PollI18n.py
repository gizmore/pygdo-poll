import asyncio
import hashlib
import json

from gdo.base.Application import Application
from gdo.base.Exceptions import GDOException
from gdo.base.IPC import IPC
from gdo.base.Logger import Logger
from gdo.base.Util import module_enabled
from gdo.language.GDO_I18n import GDO_I18n
from gdo.language.GDO_Language import GDO_Language
from gdo.language.WithTranslation import WithTranslation


class PollI18n(WithTranslation):
    I18N_FIELDS = ()
    I18N_KIND = ''

    def translation_source(self, fields):
        return {field: self.gdo_val(field) for field in fields}

    @staticmethod
    def translation_revision(text):
        return hashlib.sha256(json.dumps(text).encode()).hexdigest()

    def gdo_after_create(self, gdo):
        super().gdo_after_create(gdo)
        self.queue_translations(self.I18N_FIELDS)

    def gdo_before_update(self, gdo):
        super().gdo_before_update(gdo)
        fields = tuple(field for field in self.I18N_FIELDS if self._all_dirty or field in self._dirty)
        self._changed_translation_fields = ()
        if fields and (previous := self.translation_row(self.get_id(), lock=bool(Application.transaction_depth()))):
            self._changed_translation_fields = tuple(
                field for field in fields if self.gdo_val(field) != previous.gdo_val(field))

    def gdo_after_update(self, gdo):
        super().gdo_after_update(gdo)
        fields = self._changed_translation_fields
        if not fields:
            return
        if table_id := self.translation_table_id():
            table = GDO_I18n.table()
            for field in fields:
                table.delete_by_vals({
                    'i18n_table': table_id, 'i18n_object': self.translation_object_key(), 'i18n_field': field,
                })
        if self.I18N_KIND == 'poll' and 'poll_title' in fields:
            from gdo.poll.module_poll import module_poll
            module_poll.invalidate_sidebar()
        self.queue_translations(fields)

    def queue_translations(self, fields):
        source = self.translation_source(fields)
        fields = tuple(field for field, text in source.items() if isinstance(text, str) and text.strip())
        if not fields:
            return
        revisions = ','.join(self.translation_revision(source[field]) for field in fields)
        args = (self.I18N_KIND, self.get_id(), ','.join(fields), revisions)
        if Application.transaction_depth():
            Application.defer_after_commit(self.enqueue_translation, args)
        else:
            self.enqueue_translation(args)

    @staticmethod
    def enqueue_translation(args):
        if not Application.is_unit_test() and module_enabled('translate'):
            IPC.send_to_dog('poll.ipc_translate', args)

    @classmethod
    def translation_row(cls, row_id, lock=False):
        query = cls.table().select().where(f'{cls.I18N_PK}={cls.table().quote(row_id)}').nocache()
        if lock:
            query.for_update()
        result = query.exec()
        try:
            return result.fetch_object()
        finally:
            result.close()

    @classmethod
    async def translate_revision(cls, row_id, fields, revisions):
        if (not fields or len(fields) != len(revisions) or any(field not in cls.I18N_FIELDS for field in fields)
                or not module_enabled('translate')):
            return
        from gdo.translate.GTranslate import GTranslate, GTranslateError
        from gdo.translate.module_translate import module_translate

        if not (key := module_translate.instance().cfg_google_api_key()):
            return
        row = cls.translation_row(row_id)
        if not row:
            return
        source = {field: text for field, revision in zip(fields, revisions)
                  if (text := row.gdo_val(field)) and cls.translation_revision(text) == revision}
        if not source or not row.translation_table_id():
            return
        languages = tuple(lang.get_id() for lang in
                          GDO_Language.table().select().where('lang_supported=1').nocache().exec())
        # No transactions or row locks while waiting for the translation service.
        async def translate(iso):
            try:
                return iso, await asyncio.wait_for(
                    GTranslate.translate_many(source.values(), target=iso, api_key=key), timeout=5)
            except (TimeoutError, GTranslateError):
                Logger.warning(f'Poll translations unavailable for {iso}.')
                return iso, ()

        for offset in range(0, len(languages), 4):
            for iso, translated in await asyncio.gather(*(translate(iso) for iso in languages[offset:offset + 4])):
                if translated and not cls.store_translations(row_id, source, iso, translated):
                    return  # The source changed or was deleted while the API ran.

    @classmethod
    def store_translations(cls, row_id, source, language, translated):
        db = Application.db()
        db.begin()
        try:
            row = cls.translation_row(row_id, lock=True)
            current = row.translation_source(source) if row else {}
            if not any(current.get(field) == text for field, text in source.items()):
                db.rollback()
                return False
            for field, value in zip(source, translated):
                if current[field] != source[field] or value.source_language == language or not value.text.strip():
                    continue
                try:
                    row.set_translation(field, language, value.text, overwrite=False)
                except GDOException:
                    # A translation can exceed the field's storage/display limits.
                    continue
            db.commit()
        except Exception:
            db.rollback()
            raise
        if cls.I18N_KIND == 'poll' and current.get('poll_title') == source.get('poll_title') and 'poll_title' in source:
            from gdo.poll.module_poll import module_poll
            module_poll.invalidate_sidebar()
        return True
