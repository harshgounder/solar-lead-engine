PYTHON ?= /tmp/rival-venv/bin/python

.PHONY: check test budget hygiene em-dash backend-gone

check: test budget hygiene

test:
	$(PYTHON) -m pytest -q

budget:
	$(PYTHON) tools/budget.py

# The two hygiene sweeps. Neither embeds a literal em dash: the check looks
# for the code point by name so this file stays clean.
hygiene: em-dash backend-gone

em-dash:
	@$(PYTHON) -c "import pathlib,sys; d=[p for r in ('core','flow','api','tools','tests') for p in pathlib.Path(r).rglob('*') if p.is_file() and '\u2014' in p.read_text(encoding='utf-8', errors='ignore')]; [print('em dash in', p) for p in d]; sys.exit(1 if d else 0)" && echo "no em dashes"

backend-gone:
	@test ! -d backend/app && echo "backend/app is gone"
