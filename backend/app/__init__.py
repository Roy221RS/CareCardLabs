"""Application package bootstrap.

Load the gitignored repo-root ``.env`` before ``app.config`` creates the
process-wide ``settings`` object. No network calls and no secrets are logged.
"""

from app._dotenv import load_repo_dotenv

load_repo_dotenv()
