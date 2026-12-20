import os
from pathlib import Path

os.environ.setdefault('OTEL_SDK_DISABLED', 'true')
os.environ.setdefault('CREWAI_TRACING_ENABLED', 'false')
os.environ.setdefault('CREWAI_TELEMETRY_ENABLED', 'false')
os.environ.setdefault('CREWAI_STORAGE_DIR', str((Path.cwd() / 'data' / 'crewai').resolve()))
