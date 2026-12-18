# Operational Scripts

Utility scripts for MOC Study DB (seeding helpers, batch PDF ingestion in Slice 002, and backup/restore verification in Slice 008).

## Slice 001 Bootstrap Commands

Run inside the `api` container:

```bash
python manage.py migrate
python manage.py seed_superadmin
python manage.py seed_taxonomy
```
