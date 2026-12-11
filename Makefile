# 常用命令（Windows 下可直接照 README 里的命令跑）
PY ?= python
export PYTHONPATH := src

.PHONY: install test ingest ask eval demo serve clean

install:
	$(PY) -m pip install -e ".[api,dev]"

test:
	$(PY) -m pytest -q

ingest:
	$(PY) -m docintel ingest

ask:
	$(PY) -m docintel ask "$(Q)" --trace

eval:
	$(PY) -m docintel eval --gate 0.8

demo:
	$(PY) scripts/demo.py

serve:
	$(PY) -m docintel serve --port 8000

clean:
	rm -rf data/out/*.db data/out/*.json .pytest_cache
