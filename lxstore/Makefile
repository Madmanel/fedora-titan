PYTHON ?= python3

.PHONY: run install uninstall test snapshots clean

run:
	$(PYTHON) -m lxstore

install:
	./install.sh

uninstall:
	./uninstall.sh

test:
	QT_QPA_PLATFORM=offscreen $(PYTHON) -m unittest discover -s tests -v

snapshots:
	QT_QPA_PLATFORM=offscreen $(PYTHON) tests/snapshots.py /tmp/lxstore-shots

clean:
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
	rm -rf build dist *.egg-info
