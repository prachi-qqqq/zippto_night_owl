.PHONY: install all test dashboard

install:
	pip install -r requirements.txt

all:
	python run_all.py

test:
	pytest tests/

dashboard:
	streamlit run dashboard/app.py
