# Firmware

`generated/` is written by `uv run rb firmware <project>` from `../specs.yaml`. It contains joint names,
servo channels, limits in radians and torque limits, as a C header and a MicroPython module.
Include it and do not edit it. Change specs.yaml and regenerate, so firmware limits can never drift
from the CAD and sim limits.

Put your own code next to it, e.g. `arduino/`, `micropython/`, `esp-idf/` or a ROS 2 package `ros2/<pkg>/`.
Units here follow ROS 2 / sim: m, kg, rad, N.
