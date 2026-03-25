.PHONY: install dev-install backtest walkforward paper paper-once copy-paper paper-vs-copy live news copy dashboard test lint

install:
	python3 -m venv .venv
	. .venv/bin/activate && pip install --upgrade pip && pip install -e .

dev-install:
	python3 -m venv .venv
	. .venv/bin/activate && pip install --upgrade pip && pip install -e .[dev]

backtest:
	. .venv/bin/activate && ctb backtest

walkforward:
	. .venv/bin/activate && ctb walk-forward

paper:
	. .venv/bin/activate && ctb paper

paper-once:
	. .venv/bin/activate && ctb paper --loops 1

copy-paper:
	. .venv/bin/activate && ctb copy-paper

paper-vs-copy:
	. .venv/bin/activate && ctb paper-vs-copy --days 7

live:
	. .venv/bin/activate && ctb live

news:
	. .venv/bin/activate && ctb news

copy:
	. .venv/bin/activate && ctb copy

dashboard:
	. .venv/bin/activate && streamlit run streamlit_app.py

test:
	. .venv/bin/activate && pytest -q

lint:
	. .venv/bin/activate && ruff check src tests
