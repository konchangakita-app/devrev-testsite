"""Vercel Serverless エントリ（FastAPI + Mangum）。"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESTAURANT = ROOT / "sites" / "restaurant"
EMPLOYEE = ROOT / "sites" / "employee"
for path in (ROOT, RESTAURANT, EMPLOYEE):
    entry = str(path)
    if entry not in sys.path:
        sys.path.insert(0, entry)

from mangum import Mangum  # noqa: E402

if os.getenv("VERCEL_ENV") == "preview" and os.getenv("SUPPORT_MODE") == "conversation-preview":
    from sites.support.main import preview_app as app
else:
    from app.main import app

handler = Mangum(app, lifespan="off")
