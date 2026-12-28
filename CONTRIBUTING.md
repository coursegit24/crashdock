# Contributing

The most useful help is a real freight problem that the cases miss, or a case you think is unfair.

## Setup

```bash
python -m venv .venv
. .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
crashdock validate
pytest
```

Database tests are skipped unless `TEST_DATABASE_URL` points to an empty Postgres database.

## Adding a use case

1. Add a `Family` in `families.py`. Work out two or three answers by hand first and put them in `tests/test_bench.py`.
2. Teach the reference solver in `agents/reference.py` to solve it from the documents alone. Do not import from
   `families.py`: the two must stay separate, or they cannot check each other.
3. Run `crashdock validate --seeds 100`. Both must agree on every case.
4. Run `crashdock demo` if the change affects the try-it page or the desk briefings.
5. If you change a human surface, run `crashdock play` and work one freight case and one desk case.

## Rules

* Invented names, rates and shipments only.
* Cite a public source for any industry claim, say how far to trust it, and never reword what it says.
* AI-assisted code is welcome. Say so in the pull request, and be ready to explain every line.
