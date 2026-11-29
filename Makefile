.PHONY: dev dev-backend dev-frontend test

dev:
	(cd backend && python -m uvicorn app.main:app --reload --port 8000) & (cd frontend && npm run dev) & wait

dev-backend:
	cd backend && python -m uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

test:
	cd backend && python -m pytest
