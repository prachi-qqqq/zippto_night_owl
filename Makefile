# Makefile — Zippto Night Owl (targets extended in later phases)

.PHONY: download profile clean test

download:
	python src/00_download.py

profile:
	python src/01_profile.py

clean:
	python src/02_clean.py

test:
	pytest tests/test_phase1.py
