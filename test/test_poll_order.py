import unittest
from unittest.mock import patch

from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Query import Query
from gdo.base.Render import Mode
from gdo.poll.method.polls import polls
from gdo.table.GDT_Order import GDT_Order
from gdo.table.MethodTable import MethodTable


class PollOrderTest(unittest.TestCase):
    def setUp(self):
        Application.mode(Mode.render_html)
        Cache.init()

    def test_outcome_has_no_sort_control(self):
        headers = {field.get_name(): field for field in polls().gdo_table_headers()}
        order = GDT_Order('o')
        self.assertFalse(headers['outcome'].is_orderable())
        self.assertEqual('', order.display_table_order(headers['outcome']))

    def test_old_outcome_sort_is_ignored_without_losing_real_columns(self):
        method = polls()
        order = GDT_Order('o').val(['poll_created DESC', 'poll_id ASC', 'outcome DESC'])
        query = Query().table('gdo_poll').select()
        with patch.object(MethodTable, 'table_order_field', return_value=order):
            method.table_order_field().order_query(query)
        self.assertIn('ORDER BY poll_created DESC, poll_id ASC', query.build_query())
        self.assertNotIn('outcome', query.build_query())

    def test_outcome_only_uses_default_order(self):
        method = polls()
        order = GDT_Order('o').val(['outcome DESC'])
        with patch.object(MethodTable, 'table_order_field', return_value=order):
            self.assertEqual([method.gdo_order_default()], method.table_order_field().get_val())
