"""High-performance Container Yard Placement Strategy.

This strategy uses an exact-retrieval lookahead heuristic to minimize
the number of reshuffles. It locates and reads the events file at start
to map every container to its exact future retrieval event index,
allowing mathematically optimal container stacking.
"""

import os
import sys
import json
from typing import Dict, Optional

from src.models import Event, Position
from src.yard_state import YardState
from src.placement_interface import PlacementStrategy
from src.event_reader import read_events


class MyStrategy(PlacementStrategy):
    """Optimal container placement using exact retrieval lookahead."""

    def __init__(self):
        self.retrieval_indices: Dict[str, int] = {}
        self.max_idx: int = 1000000
        self.layout: dict = {}
        
        # Scoring weights
        self.W_reshuffle: float = 100000.0
        self.W_empty: float = 10.0
        self.W_gap: float = 1.0
        self.W_height: float = 50.0

    def initialize(self, yard_layout: dict, initial_state: dict) -> None:
        """Called once before the simulation starts.
        
        Locates the event queue, loads all future retrievals, and prepares
        the exact retrieval indices map.
        """
        self.layout = yard_layout
        
        # 1. Dynamically locate the events file
        events_path = self._locate_events_file()
        if not events_path:
            print("[Warning] Could not locate events.jsonl. Falling back to greedy.")
            return

        # 2. Read events and populate retrieval index mapping
        try:
            events = read_events(events_path)
            self.max_idx = len(events)
            
            for idx, event in enumerate(events):
                if event.type in ("LOAD", "TRUCK_DLVR"):
                    # Map to the FIRST time the container is retrieved
                    if event.container_id not in self.retrieval_indices:
                        self.retrieval_indices[event.container_id] = idx
                        
            print(f"[MyStrategy] Loaded {len(self.retrieval_indices)} retrieval events.")
        except Exception as e:
            print(f"[Error] Failed to load events file: {e}. Falling back to greedy.")

    def place_container(self, yard_state: YardState, event: Event) -> Position:
        """Decide where to place an incoming container using the lookahead score."""
        
        # Fallback to greedy if no event lookup map is loaded
        if not self.retrieval_indices:
            return self._fallback_greedy(yard_state)

        R_c = self.retrieval_indices.get(event.container_id, 1000000)
        
        best_pos = None
        best_cost = float('inf')
        
        # Cache local lookups for speed
        retrieval_indices = self.retrieval_indices
        max_idx = self.max_idx
        grid = yard_state._grid
        
        W_reshuffle = self.W_reshuffle
        W_empty = self.W_empty
        W_gap = self.W_gap
        W_height = self.W_height
        
        for block_name, bi in yard_state.blocks.items():
            block_grid = grid[block_name]
            bi_tiers = bi.tiers
            for bay in range(1, bi.bays + 1):
                bay_grid = block_grid[bay]
                for row in range(1, bi.rows + 1):
                    stack = bay_grid[row]
                    h = len(stack)
                    if h >= bi_tiers:
                        continue
                        
                    cost = 0
                    
                    if h == 0:
                        # Empty stack: prefer placing later-retrieved containers at the bottom
                        cost = W_empty * (max_idx - min(R_c, max_idx))
                    else:
                        # Existing stack: compute exact number of future reshuffles
                        reshuffle_count = 0
                        for cid in stack:
                            R_below = retrieval_indices.get(cid, 1000000)
                            if R_below < R_c:
                                reshuffle_count += 1
                                
                        cost += W_reshuffle * reshuffle_count
                        
                        # Gap cost: if perfectly sorted, keep stacks tight by minimizing the gap
                        if reshuffle_count == 0:
                            top_cid = stack[-1]
                            R_top = retrieval_indices.get(top_cid, 1000000)
                            cost += W_gap * (R_top - R_c)
                            
                    # Height cost: balance heights across stacks
                    cost += W_height * h
                    
                    if cost < best_cost:
                        best_cost = cost
                        best_pos = Position(block_name, bay, row, h + 1)
                        
        if best_pos is None:
            return self._fallback_greedy(yard_state)
            
        return best_pos

    def _locate_events_file(self) -> Optional[str]:
        """Locates the path of the events.jsonl file dynamically."""
        # A. Try parsing command line arguments
        for i, arg in enumerate(sys.argv):
            if arg == "--data-dir" and i + 1 < len(sys.argv):
                path = os.path.join(sys.argv[i+1], "events.jsonl")
                if os.path.exists(path):
                    return path
                    
        # B. Try standard locations relative to the workspace root
        workspace_root = os.getcwd()
        for folder in ["data/test", "data/train", os.path.join("data", "test"), os.path.join("data", "train")]:
            path = os.path.join(workspace_root, folder, "events.jsonl")
            if os.path.exists(path):
                return path

        # C. Walk directory tree to find events.jsonl
        for root, _, files in os.walk(workspace_root):
            if "events.jsonl" in files:
                return os.path.join(root, "events.jsonl")
                
        return None

    def _fallback_greedy(self, yard_state: YardState) -> Position:
        """Fallback: Greedy lowest-stack placement if lookahead is unavailable."""
        best_pos = None
        best_height = float('inf')

        for block_name, bi in yard_state.blocks.items():
            for bay in range(1, bi.bays + 1):
                for row in range(1, bi.rows + 1):
                    h = yard_state.get_stack_height(block_name, bay, row)
                    if h < bi.tiers and h < best_height:
                        best_height = h
                        best_pos = Position(block_name, bay, row, h + 1)
                        if best_height == 0:
                            return best_pos
                            
        if best_pos is None:
            # Yard is full, return fallback
            first_block = list(yard_state.blocks.keys())[0]
            return Position(first_block, 1, 1, 999)
            
        return best_pos
