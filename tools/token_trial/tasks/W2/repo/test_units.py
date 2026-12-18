import unittest

import units


class Units(unittest.TestCase):
    def test_kmh_to_ms(self):
        self.assertAlmostEqual(units.kmh_to_ms(36.0), 10.0)

    def test_round_trip(self):
        self.assertAlmostEqual(units.ms_to_kmh(units.kmh_to_ms(50.0)), 50.0)

    def test_c_to_k(self):
        self.assertAlmostEqual(units.c_to_k(0.0), 273.15)

    def test_temperature_label(self):
        self.assertEqual(units.unit_label("temperature"), "K")

    def test_speed_label_is_si(self):  # PRJ-007 (open)
        self.assertEqual(units.unit_label("speed"), "m/s")


if __name__ == "__main__":
    unittest.main()
