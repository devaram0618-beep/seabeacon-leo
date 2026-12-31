.PHONY: setup test lint selftest cpp-check demo

setup:
	pip install -e .[dev]

test:
	pytest -q

lint:
	ruff check src tests tools/bench

selftest:
	python -m seabeacon selftest

cpp-check:
	g++ -std=c++17 -O2 -I firmware/beacon/src firmware/tools/frame_host_test.cpp -o /tmp/frame_host_test && /tmp/frame_host_test firmware/tools/vectors.json

demo:
	python -m seabeacon virtual --accelerated --serve
