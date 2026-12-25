"""DataAgentSwarm: many small agents that read your files, forecast, check each other, and put what matters on one page."""
import os

os.environ["ORT_DISABLE_TELEMETRY"] = "1"       # the library onnxruntime tells its makers that it is used, unless this is there before it starts. Nothing leaves this PC
