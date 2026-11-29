# Simulation

Generated (do not edit, regenerate with `uv run rb sim <project>`):
- `exports/urdf/<robot>.urdf` is for Isaac Sim / Isaac Lab / ROS 2. It is SI, its meshes are scaled 0.001 and its collisions are primitives.
- `exports/urdf/<robot>.mjcf.xml` is for MuJoCo, the local sim on a Mac.

Put hand-written sim code here: Isaac Lab task configs, RL training scripts, MuJoCo controllers.
Remote Isaac Sim checks use `tools/isaac/verify_robot_physics.py` (see docs/ITERATION_LOOP.md, L6).
