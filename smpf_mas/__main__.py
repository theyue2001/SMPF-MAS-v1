import json
import sys

from .cli import main
from .control import ControlError
from .isolation.package import PackageError
from .runguard import RunOwned, SandboxError

try:
    code = main()
except (ControlError, RunOwned, SandboxError, PackageError) as exc:  # 0.13.0: a refusal is reported, not a traceback
    sys.stderr.write(json.dumps({"error": getattr(exc, "code", type(exc).__name__), "detail": str(exc)},
                                ensure_ascii=False, indent=2) + "\n")
    code = 3
raise SystemExit(code)
