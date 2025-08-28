### StockyBot CLI — Quick Start

Get fake stocks into your database with the fewest steps.

### 1) Install

```powershell
cd ..\..\..
pip install -r apps/api/requirements.txt
```

### 2) Set env (place a .env file in apps/api/scripts/)

```env
OPENAI_API_KEY=your_openai_key
DATABASE_URL=your_database_url
```

Examples:
- PostgreSQL: `postgresql+psycopg://user:pass@localhost:5432/stocky`
- SQLite file: `sqlite:///../stocky.db`

### 3) Generate stocks

```powershell
cd apps\api\scripts
python createstocks.py create 20 --batch 10 --force
```

### 4) See what you made

```powershell
python createstocks.py list -l 20
```

That’s it.


