"""The tracker: everything a rollout team would run. It reads only the raw tables.

Rule: no module in this package may import rollout.groundtruth, rollout.generator or
rollout.evaluation, or refer to the ground-truth folder. tests/test_truth_isolation.py
enforces it.
"""
