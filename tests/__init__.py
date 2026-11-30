import os
import tempfile

# 0.13.0 control plane: the audit mirror of every test run goes to a throw-away folder, never ~/.smpf_mas/audit.
os.environ.setdefault("SMPF_AUDIT_ROOT", tempfile.mkdtemp(prefix="smpf_test_audit_"))
