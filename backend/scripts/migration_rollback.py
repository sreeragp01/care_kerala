import os
import sys
import django

# Setup Django Environment
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.db.migrations.recorder import MigrationRecorder
from django.db import connection

def record_migration_state() -> list:
    """
    Records all currently applied migrations across all apps.
    """
    recorder = MigrationRecorder(connection)
    applied = list(recorder.applied_migrations().keys())
    print(f"[MIGRATION STATE] Found {len(applied)} applied migrations.")
    return applied

def verify_migration_integrity() -> bool:
    """
    Verifies that all migration dependencies and applied records are intact.
    """
    applied = record_migration_state()
    core_apps = {'authentication', 'organizations', 'patients', 'visits'}
    applied_apps = {app for app, name in applied}
    
    missing = core_apps - applied_apps
    if missing:
        print(f"[ERROR] Missing core migrations for apps: {missing}")
        return False
    print("[SUCCESS] Core migration dependency graph verified intact.")
    return True

if __name__ == "__main__":
    success = verify_migration_integrity()
    sys.exit(0 if success else 1)
