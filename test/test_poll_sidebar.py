import unittest
from types import SimpleNamespace
from unittest.mock import patch

from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.base.Trans import Trans
from gdo.poll.module_poll import module_poll
from gdo.ui.GDT_Bar import GDT_Bar


class PollSidebarTest(unittest.TestCase):
    def test_poll_links_use_normal_markup_in_the_left_sidebar(self):
        Application.mode(Mode.render_html)
        bar = GDT_Bar()
        right_bar = GDT_Bar()
        title = 'Cheese < toast & "crackers"?'
        with (patch.object(module_poll, 'get_sidebar_polls', return_value=(('7', title), ('8', 'Tea?'))),
              patch.object(module_poll, 'href', side_effect=lambda method, query='': f'/poll/{method}?x=1{query}'),
              Trans('en')):
            module_poll().gdo_init_sidebar(SimpleNamespace(_left_bar=bar, _right_bar=right_bar))
            rendered = bar.render_bar_fields()

        self.assertFalse(right_bar.get_fields())
        self.assertEqual(3, rendered.count('<li><a '))
        self.assertEqual(2, rendered.count('data-poll-sidebar-item="1"'))
        self.assertIn('title="Cheese &lt; toast &amp; &quot;crackers&quot;?"', rendered)
        self.assertNotIn('Cheese < toast', rendered)
        self.assertNotIn('Poll: ', rendered)
