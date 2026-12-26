import os
import sys
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

os.chdir(root_dir)

from dotenv import load_dotenv
load_dotenv(root_dir / ".env", override=True)

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "artemis.interfaces.ws_gateway:app",
        host="0.0.0.0",
        port=8000,
        log_level="info",
        access_log=True,
        reload=False,
    )
