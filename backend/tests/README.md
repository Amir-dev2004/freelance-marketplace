# Backend unit tests

The test suite contains 15 independent unit tests covering:

- User-role lookup and authorization (including Admin restrictions)
- Account-status messages
- Signup/login request validation and password rules
- Project publication and skill-ID validation
- Message-body validation

Run from the `backend` directory:

```powershell
python -m unittest discover -s tests -v
```

The tests use mocked database sessions for authorization checks and do not require
a running SQL Server instance.

## Multi-session tests (pytest)

`test_multi_session.py` checks independent sessions for several users/tabs with an in-memory SQLite
database (also no SQL Server needed). It uses pytest fixtures, so run the whole suite with:

```powershell
python -m pytest -q
```

`python -m unittest discover -s tests -v` still runs the unit tests above; pytest-style tests are
simply not collected by `unittest`.
