from gdo.language.WithTranslation import WithTranslation


class PollI18n(WithTranslation):
    def on_translation_changed(self, field):
        if field == 'poll_title':
            from gdo.poll.module_poll import module_poll
            module_poll.invalidate_sidebar()
