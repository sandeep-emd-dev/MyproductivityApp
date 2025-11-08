-- schema.sql
-- Daily Entries (Needs user_id)
CREATE TABLE daily_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    entry_date TEXT NOT NULL,
    todays_wins TEXT,
    gratitude_moment TEXT,
    learning_reflection TEXT,
    financial_checkin TEXT,
    FOREIGN KEY (user_id) REFERENCES users (id),
    -- Optional: Ensure only one entry per user per date
    UNIQUE (user_id, entry_date)
);

-- To-Dos (FIXED: user_id already present)
CREATE TABLE todos_tomorrow (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    task TEXT NOT NULL,
    time TEXT,
    type_of_activity TEXT,
    status TEXT DEFAULT 'pending',
    priority TEXT,
    date_added TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id)
);

-- Tasks to Check (Needs user_id)
CREATE TABLE tasks_to_check (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    task_name TEXT NOT NULL,
    time_status TEXT,
    minutes_used INTEGER,
    category TEXT,
    date_added TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id)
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

-- Principles (Needs user_id for ownership and deletion)
CREATE TABLE principles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    principle_text TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id)
);


CREATE TABLE daily_habits (
	    id INTEGER PRIMARY KEY AUTOINCREMENT,
	    user_id INTEGER NOT NULL,
	    content TEXT NOT NULL,
	    type TEXT, -- e.g., 'Sleep', 'Diet', 'Code'
	    FOREIGN KEY (user_id) REFERENCES users (id)
);

-- New Table 2: Tracks the completion of a habit on a specific day
CREATE TABLE habit_completion (
	    id INTEGER PRIMARY KEY AUTOINCREMENT,
	    user_id INTEGER NOT NULL,
	    habit_id INTEGER NOT NULL,
	    -- Store date as 'YYYY-MM-DD'
    date TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id),
    FOREIGN KEY (habit_id) REFERENCES daily_habits (id)
);


