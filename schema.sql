-- schema.sql

CREATE TABLE daily_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_date TEXT NOT NULL UNIQUE,
    todays_wins TEXT,
    gratitude_moment TEXT,
    learning_reflection TEXT,
    financial_checkin TEXT
);

CREATE TABLE todos_tomorrow (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task TEXT NOT NULL,
    time TEXT,
    type_of_activity TEXT,
    status TEXT DEFAULT 'pending',
    priority TEXT,
    date_added TEXT NOT NULL
);

CREATE TABLE tasks_to_check (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_name TEXT NOT NULL,
    time_status TEXT,
    minutes_used INTEGER,
    category TEXT,
    date_added TEXT NOT NULL
);

CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

-- Add this new table for quotes
CREATE TABLE quotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quote TEXT NOT NULL,
    author TEXT
);

CREATE TABLE principles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    principle_text TEXT NOT NULL
);

