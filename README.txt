ECONOMY DASHBOARD  (FastAPI backend + SQLite + Streamlit frontend)

1) Install (once), in the economy_project folder:
     python -m pip install -r requirements.txt

2) Terminal 1 - backend:
     cd backend
     python -m uvicorn main:app --reload
   First run downloads World Bank data (internet needed) and creates economy.db.
   API docs: http://127.0.0.1:8000/docs

3) Terminal 2 - frontend:
     cd frontend
     python -m streamlit run app.py
