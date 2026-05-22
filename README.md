# Smart Task Management System

A simple Python/Flask task management application with PostgreSQL persistence, REST APIs, analytics, and real-time WebSocket updates.

## Features

- User registration, login, and logout
- Add, update, delete, and list tasks via REST API
- Task fields: title, description, priority, status, created date
- PostgreSQL data storage using SQLAlchemy
- Analytics summary using Pandas and NumPy
- Real-time task update notifications using Flask-SocketIO
- Responsive HTML/CSS frontend

## Setup

1. Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

2. Create a PostgreSQL database. Example:

```sql
CREATE DATABASE taskmanager;
```

3. Copy `.env.example` to `.env` and update credentials:

```powershell
copy .env.example .env
```

4. Edit `.env` and set the correct PostgreSQL connection string and secret key:

```text
DATABASE_URL=postgresql://postgres:<your_password>@localhost:5432/taskmanager
SECRET_KEY=your-secret-key
```

5. Optionally load environment variables in PowerShell:

```powershell
$env:DATABASE_URL = 'postgresql://postgres:<your_password>@localhost:5432/taskmanager'
$env:SECRET_KEY = 'your-secret-key'
```

4. Run the application:

```powershell
python app.py
```

5. Open the browser at `http://localhost:5000`

## API Endpoints

- `GET /api/tasks` - list tasks
- `POST /api/tasks` - add a task
- `PUT /api/tasks/<id>` - update a task
- `DELETE /api/tasks/<id>` - delete a task
- `GET /api/analytics` - fetch analytics summary

## Notes

- The app creates database tables automatically on first request.
- WebSocket updates are broadcast to connected clients when tasks change.
