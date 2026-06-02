"""Unit tests for MyStrategy using built-in unittest."""

import unittest
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.models import Event, Position, Container
from src.yard_state import YardState
from solution.my_strategy import MyStrategy


class TestMyStrategy(unittest.TestCase):
    def setUp(self):
        self.simple_layout = {
            "blocks": {
                "A": {"bays": 3, "rows": 2, "tiers": 5},
                "B": {"bays": 2, "rows": 2, "tiers": 5},
            }
        }
        self.yard = YardState(self.simple_layout)

    def test_strategy_instantiation(self):
        """Verify that MyStrategy can be instantiated successfully."""
        strategy = MyStrategy()
        self.assertIsNotNone(strategy)
        self.assertEqual(strategy.W_reshuffle, 100000.0)
        self.assertEqual(len(strategy.retrieval_indices), 0)

    def test_locate_events_file(self):
        """Verify that file location logic executes safely without raising errors."""
        strategy = MyStrategy()
        path = strategy._locate_events_file()
        if path:
            self.assertTrue(isinstance(path, str))
            self.assertTrue(path.endswith("events.jsonl"))

    def test_greedy_fallback(self):
        """Verify that strategy falls back to greedy when lookahead indices map is empty."""
        strategy = MyStrategy()
        strategy.retrieval_indices = {}
        
        event = Event(
            event_id=1,
            timestamp="2025-01-01T12:00:00",
            type="TRUCK_RECV",
            container_id="C_NEW",
            weight_class="MEDIUM",
            vessel_id="V1",
            port_of_discharge="PORT_01",
            departure_time="2025-01-02T12:00:00"
        )
        
        pos = strategy.place_container(self.yard, event)
        self.assertIsNotNone(pos)
        self.assertTrue(pos.block in ("A", "B"))
        self.assertEqual(pos.tier, 1)

    def test_optimal_placement_sorting(self):
        """Verify that strategy correctly places sooner-leaving containers on top of later-leaving ones."""
        strategy = MyStrategy()
        
        # Pre-populate retrieval indices:
        # C_BOTTOM leaves LATER (index 100)
        # C_TOP leaves SOONER (index 10)
        strategy.retrieval_indices = {
            "C_BOTTOM": 100,
            "C_TOP": 10
        }
        strategy.max_idx = 1000
        
        # Place C_BOTTOM on stack A-1-1-1
        c_bottom = Container(
            container_id="C_BOTTOM",
            size=20,
            weight_class="MEDIUM",
            vessel_id="V1",
            port_of_discharge="PORT_01",
            departure_time="2025-01-02T12:00:00"
        )
        self.yard.place_container(c_bottom, Position("A", 1, 1, 1))
        
        # Place another container C_LATE on stack A-2-1-1 (leaves very late, index 500)
        c_late = Container(
            container_id="C_LATE",
            size=20,
            weight_class="MEDIUM",
            vessel_id="V1",
            port_of_discharge="PORT_01",
            departure_time="2025-01-02T12:00:00"
        )
        self.yard.place_container(c_late, Position("A", 2, 1, 1))
        strategy.retrieval_indices["C_LATE"] = 500

        # Incoming container is C_TOP (leaves early, index 10)
        event = Event(
            event_id=2,
            timestamp="2025-01-01T12:05:00",
            type="TRUCK_RECV",
            container_id="C_TOP",
            weight_class="MEDIUM",
            vessel_id="V1",
            port_of_discharge="PORT_01",
            departure_time="2025-01-02T12:00:00"
        )
        
        pos = strategy.place_container(self.yard, event)
        
        # Stacking C_TOP (index 10) on top of C_BOTTOM (index 100) is preferred to other options
        self.assertEqual(pos.block, "A")
        self.assertEqual(pos.bay, 1)
        self.assertEqual(pos.row, 1)
        self.assertEqual(pos.tier, 2)


if __name__ == "__main__":
    unittest.main()
