#!/bin/bash
# Start both backend and frontend for local development.
# Usage: ./run.sh
# Requires: ANTHROPIC_API_KEY in backend/.env (or exported in the shell)

set -e

DIR="$(cd "$(dirname "$0")" && pwd)"

if [ -z "$ANTHROPIC_API_KEY" ] && ! grep -q "^ANTHROPIC_API_KEY=sk-" "$DIR/backend/.env" 2>/dev/null; then
  echo "⚠️  ANTHROPIC_API_KEY not found."
  echo "  Add it to backend/.env:  ANTHROPIC_API_KEY=sk-ant-..."
  exit 1
fi

echo "🚀 Starting Resume Scorer..."

# Start backend
echo "📦 Starting backend (port 8000)..."
cd "$DIR/backend"
source venv/bin/activate
uvicorn app.main:app --reload --port 8000 &
BACKEND_PID=$!

# Start frontend
echo "🎨 Starting frontend (port 5173)..."
cd "$DIR/frontend"
npx vite --port 5173 &
FRONTEND_PID=$!

echo ""
echo "✅ Resume Scorer running:"
echo "   Frontend: http://localhost:5173"
echo "   Backend:  http://localhost:8000"
echo "   API docs: http://localhost:8000/docs"
echo ""
echo "Press Ctrl+C to stop."

# Trap to kill both on exit
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM
wait
