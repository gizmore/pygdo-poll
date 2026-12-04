import unittest
from types import SimpleNamespace
from unittest.mock import patch

from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.base.Trans import Trans
from gdo.poll.module_poll import module_poll
from gdo.ui.GDT_Bar import GDT_Bar


class PollSidebarTest(unittest.TestCase):
    def test_questions_use_normal_sidebar_link_markup(self):
        Application.mode(Mode.render_html)
        bar = GDT_Bar()
        title = 'Cheese < toast & "crackers"?'
        with (patch.object(module_poll, 'get_sidebar_polls', return_value=(('7', title), ('8', 'Tea?'))),
              patch.object(module_poll, 'href', side_effect=lambda method, query='': f'/poll/{method}?x=1{query}'),
              Trans('en')):
            module_poll().add_sidebar_polls(SimpleNamespace(_right_bar=bar))
            rendered = bar.render_bar_fields()

        self.assertEqual(3, rendered.count('<li><a '))
        self.assertEqual(2, rendered.count('data-poll-sidebar-item="1"'))
        self.assertIn('title="Cheese &lt; toast &amp; &quot;crackers&quot;?"', rendered)
        self.assertNotIn('Cheese < toast', rendered)
        self.assertNotIn('Poll: ', rendered)
