.PHONY: dev test build up down

dev:
	cd frontend && npm run dev

test:
	cd backend && python -m pytest
	cd frontend && npm test

build:
	cd frontend && npm run build
	docker compose build

up:
	docker compose up --build

down:
	docker compose down
