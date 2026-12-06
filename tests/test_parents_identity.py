import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"custom_components/trmnl_family_screen"))
from parents_data import validate_parent_identity

class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.a={"panel_ack_entity":"sensor.a_ack","runtime_config_ack_entity":"sensor.a_runtime","battery_sample_entity":"sensor.a_battery"}
        self.b={"names":["P1","P2"],"personal_calendars":{"P1":"calendar.a","P2":"calendar.b"},"panel_ack_entity":"sensor.b_ack","runtime_config_ack_entity":"sensor.b_runtime","battery_sample_entity":"sensor.b_battery"}
    def test_distinct_profiles(self):
        self.assertIsNone(validate_parent_identity(self.a,self.b))
    def test_parents_without_children_or_calendars(self):
        for calendars in ({}, {"P1": "calendar.a"}):
            with self.subTest(calendars=calendars):
                validate_parent_identity({}, dict(self.b, personal_calendars=calendars))

    def test_reject_cross_device(self):
        for k in self.a:
            for bk in self.a:
                with self.subTest(a=k,b=bk),self.assertRaises(ValueError):
                    validate_parent_identity(self.a,dict(self.b,**{bk:self.a[k]}))
    def test_reject_duplicate_or_wrong_domain(self):
        with self.assertRaises(ValueError):validate_parent_identity(self.a,dict(self.b,battery_sample_entity=self.b["panel_ack_entity"]))
        with self.assertRaises(ValueError):validate_parent_identity(self.a,dict(self.b,personal_calendars={"P1":"calendar.a","P2":"calendar.a"}))
        with self.assertRaises(ValueError):validate_parent_identity(self.a,dict(self.b,family_calendar="sensor.family"))
if __name__=="__main__":unittest.main()
