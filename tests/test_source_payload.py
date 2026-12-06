import json
from pathlib import Path
import sys
import unittest
sys.path.append(str(Path(__file__).resolve().parents[1] / 'custom_components' / 'trmnl_family_screen'))
from source_payload import school_payload


class SourcePayloadTest(unittest.TestCase):
    def test_invalid_payloads_fall_back(self):
        day = '2026-11-26'
        names = ['A', 'B']
        fallback = {'children': [{'name': n, 'incomplete': True} for n in names]}
        bad = [None, 'bad', 'v1|{', 'v1|[]', 'v1|null', 'v1|42',
               'v1|'+json.dumps({'date': '2026-11-25', 'children': []})]
        bad += ['v1|'+json.dumps({'date': day, 'children': c}) for c in (
            None, {}, [None], [{}], [{'name': 12}], [{'name': 'A', 'lessons': [None]}],
            [{'name': 'A', 'tomorrow': 'bad'}], [{'name': 'A', 'events': [{'date': None}]}],
            [{'name': 'A', 'tomorrow': {'events': None}}])]
        for raw in bad:
            with self.subTest(raw=raw):
                self.assertEqual(school_payload(raw, day, names), fallback)

    def test_preserves_valid_data_and_empty_weekend(self):
        day = '2026-11-26'
        for children in ([], [{'name': 'A', 'lessons': [{'period': 1, 'name': 'math'}],
                             'events': [{'date': day, 'end': day, 'name': 'event'}],
                             'tomorrow': {'date': '2026-11-27', 'lessons': []}}]):
            payload = {'date': day, 'children': children}
            self.assertEqual(school_payload('v1|'+json.dumps(payload), day, ['A', 'B']), payload)


if __name__ == '__main__':
    unittest.main()
