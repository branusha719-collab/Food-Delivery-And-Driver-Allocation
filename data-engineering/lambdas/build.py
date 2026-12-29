"""Collect what Lambda needs into lambdas/build/ before `sam build`."""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "lambdas" / "build"

shutil.rmtree(BUILD, ignore_errors=True)
shutil.copytree(ROOT / "pipeline", BUILD / "pipeline",
                ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy(ROOT / "lambdas" / "handler.py", BUILD / "handler.py")
# pandas and pyarrow come from the AWS layer, boto3 from the runtime.
(BUILD / "requirements.txt").write_text("pymongo>=4.6\n", encoding="utf-8")
print(f"Ready: {BUILD}")
