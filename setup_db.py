import sqlite3

with sqlite3.connect("focus.db") as connection:
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            s_date DATE NOT NULL, 
            duration INTEGER NOT NULL,
            notes TEXT NOT NULL,
            user_id INTEGER NOT NULL
            )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS study_goal (
            id INTEGER PRIMARY KEY,
            daily_goal INTEGER,
            weekly_goal INTEGER,
            user_id INTEGER NOT NULL
        )
""")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
""")

    cursor.execute("INSERT OR IGNORE INTO study_goal (id, daily_goal, weekly_goal) VALUES (1, 100, 500)")