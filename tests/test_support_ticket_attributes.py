"""Preserve every returned ticket field, nested/custom values, and HTML escaping."""
import json
import unittest
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sites.support.ticket_attributes import ticket_attributes


class TicketAttributeTest(unittest.TestCase):
    def test_preserves_unknown_fields_nested_values_and_empty_values(self):
        work = {'id': 'ticket/1', 'priority': 0, 'future_flag': False, 'empty': None,
                'custom_fields': {'tnt__category': '設定', 'nested': [1, False, None]},
                'tags': [], 'unknown_object': {}, 'body': 'line1\nline2'}
        fields = {a.key: a for a in ticket_attributes(work)}
        self.assertEqual(set(fields), set(work))
        self.assertEqual(fields['priority'].value, '0')
        self.assertEqual(fields['future_flag'].value, 'false')
        self.assertEqual(fields['empty'].value, 'null')
        self.assertEqual(json.loads(fields['custom_fields'].value), work['custom_fields'])
        self.assertEqual(fields['tags'].value, '[]')
        self.assertEqual(fields['unknown_object'].value, '{}')
        self.assertEqual(fields['body'].value, work['body'])

    def test_template_escapes_attribute_names_and_nested_html(self):
        from types import SimpleNamespace
        root = Path(__file__).resolve().parents[1] / 'sites/support/templates'
        env = Environment(loader=FileSystemLoader(root), autoescape=select_autoescape(['html']))
        fields = ticket_attributes({'<script>bad</script>': '<img src=x onerror=alert(1)>',
                                    'custom_fields': {'x': '</pre><script>bad</script>'}})
        html = env.get_template('ticket_attributes.html').render(ticket=SimpleNamespace(attributes=fields))
        self.assertNotIn('<script>', html)
        self.assertNotIn('<img ', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertIn('custom_fields', html)
