import sqlite3
from flask import Flask, render_template, request, g, redirect, url_for, flash
import os
from datetime import date
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import random
import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_super_secret_and_unique_key'

# --- Flask-Login Configuration ---
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# --- Database Configuration ---
DATABASE = 'database.db'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        with app.open_resource('schema.sql', mode='r') as f:
            db.cursor().executescript(f.read())
        db.commit()
    print("Database initialized successfully.")

import click
@app.cli.command('init-db')
def init_db_command():
    """Clear existing data and create new tables from schema.sql."""
    init_db()
    click.echo('Initialized the database.')

class User(UserMixin):
    def __init__(self, id, username, password_hash):
        self.id = id
        self.username = username
        self.password_hash = password_hash

    @staticmethod
    def get(user_id):
        db = get_db()
        user_data = db.execute('SELECT id, username, password_hash FROM users WHERE id = ?', (user_id,)).fetchone()
        if user_data:
            return User(user_data['id'], user_data['username'], user_data['password_hash'])
        return None

@login_manager.user_loader
def load_user(user_id):
    return User.get(user_id)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        db = get_db()
        user_data = db.execute('SELECT username FROM users WHERE username = ?', (username,)).fetchone()
        if user_data:
            flash('Username already exists.', 'error')
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
        db.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', (username, hashed_password))
        db.commit()
        flash('Registration successful! You can now log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        db = get_db()
        user_data = db.execute('SELECT id, username, password_hash FROM users WHERE username = ?', (username,)).fetchone()
        
        if user_data and check_password_hash(user_data['password_hash'], password):
            user = User(user_data['id'], user_data['username'], user_data['password_hash'])
            login_user(user)
            flash('Logged in successfully.', 'success')
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password.', 'error')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'success')
    return redirect(url_for('login'))

# --- Main Routes (Now with Quote Logic) ---
@app.route('/')
@login_required
def index():
    # Use datetime.date.today() for consistent database date comparison
    today_date = datetime.date.today().isoformat()
    db = get_db()
    user_id = g.user['id'] # Get the logged-in user ID
    
    # --- 1. ORIGINAL QUERIES ---
    
    # Fetch a random quote (unchanged)
    quote_data = db.execute("SELECT quote, author FROM quotes ORDER BY RANDOM() LIMIT 1").fetchone()
    
    # Fetch existing todos for today (unchanged)
    todos = db.execute("SELECT * FROM todos_tomorrow WHERE date_added = ? AND user_id = ? ORDER BY priority", 
                       (today_date, user_id)).fetchall()
    
    # Fetch existing tasks_to_check for today (unchanged)
    tasks_to_check = db.execute("SELECT * FROM tasks_to_check WHERE date_added = ? AND user_id = ? ORDER BY minutes_used DESC", 
                                (today_date, user_id)).fetchall()


    # --- 2. NEW HABIT & SCORING LOGIC ---
    
    # Fetch all defined recurring habits for the user
    habits = db.execute(
        'SELECT * FROM daily_habits WHERE user_id = ? ORDER BY type', (user_id,)
    ).fetchall()
    
    # Check which habits are completed today
    completed_today = db.execute(
        'SELECT habit_id FROM habit_completion WHERE user_id = ? AND date = ?',
        (user_id, today_date)
    ).fetchall()
    
    completed_habit_ids = [c['habit_id'] for c in completed_today]
    
    # Attach completion status to each habit object
    for habit in habits:
        habit_dict = dict(habit) # Convert Row to Dict if necessary
        habit_dict['is_completed'] = habit['id'] in completed_habit_ids
        
    # --- 3. SCORE CALCULATION ---
    
    # Habit Scores
    total_habits = len(habits)
    achieved_habits = len(completed_habit_ids)
    
    # To-Do Scores (assuming completed=1 means done)
    total_todos = len(todos)
    completed_todos = sum(1 for todo in todos if todo['completed'] == 1)

    # Note: If tasks_to_check also has a 'completed' status, you should include it here.
    # For simplicity, we'll only use 'todos' for the base score for now.
    
    # Final Score
    total_score = total_habits + total_todos
    achieved_score = achieved_habits + completed_todos
    
    
    # --- 4. RENDER TEMPLATE ---
    
    # Pass ALL necessary data to your template
    return render_template('entry_form.html', 
                           today_date=today_date, 
                           todos=todos, 
                           tasks_to_check=tasks_to_check, 
                           quote_data=quote_data,
                           
                           # NEW variables for habits and scoring
                           habits=habits, 
                           achieved=achieved_score, 
                           total=total_score)

@app.route('/add_entry', methods=['POST'])
@login_required
def add_entry():
    if request.method == 'POST':
        entry_date = request.form['entry_date']
        todays_wins = request.form['todays_wins']
        gratitude_moment = request.form['gratitude_moment']
        learning_reflection = request.form['learning_reflection']
        financial_checkin = request.form['financial_checkin']

        db = get_db()
        try:
            db.execute(
                "INSERT INTO daily_entries (entry_date, todays_wins, gratitude_moment, learning_reflection, financial_checkin) VALUES (?, ?, ?, ?, ?)",
                (entry_date, todays_wins, gratitude_moment, learning_reflection, financial_checkin)
            )
            db.commit()
            flash('Your daily reflection has been saved!', 'success')
        except sqlite3.IntegrityError:
            flash(f'An entry for {entry_date} already exists.', 'error')
        except Exception as e:
            flash(f'An error occurred: {e}', 'error')
            db.rollback()

        return redirect(url_for('index'))

@app.route('/view_entries')
@login_required
def view_entries():
    db = get_db()
    entries = db.execute("SELECT * FROM daily_entries ORDER BY entry_date DESC").fetchall()
    return render_template('view_entries.html', entries=entries)

@app.route('/add_todo')
@login_required
def add_todo():
    today_date = date.today().strftime('%Y-%m-%d')
    return render_template('add_todo.html', today_date=today_date)

@app.route('/add_todo_to_db', methods=['POST'])
@login_required
def add_todo_to_db():
    if request.method == 'POST':
        date_added = request.form['date_added']
        task = request.form['task']
        time = request.form['time']
        type_of_activity = request.form['type_of_activity']
        priority = request.form['priority']
        status = 'pending'

        db = get_db()
        db.execute(
            "INSERT INTO todos_tomorrow (task, time, type_of_activity, priority, status, date_added) VALUES (?, ?, ?, ?, ?, ?)",
            (task, time, type_of_activity, priority, status, date_added)
        )
        db.commit()
        flash('To-Do saved successfully!', 'success')
        return redirect(url_for('add_todo'))

@app.route('/add_task_to_check')
@login_required
def add_task_to_check():
    today_date = date.today().strftime('%Y-%m-%d')
    return render_template('add_task_to_check.html', today_date=today_date)

@app.route('/add_task_to_check_to_db', methods=['POST'])
@login_required
def add_task_to_check_to_db():
    if request.method == 'POST':
        date_added = request.form['date_added']
        task_name = request.form['task_name']
        time_status = request.form['time_status']
        minutes_used = request.form['minutes_used']
        category = request.form['category']

        db = get_db()
        db.execute(
            "INSERT INTO tasks_to_check (task_name, time_status, minutes_used, category, date_added) VALUES (?, ?, ?, ?, ?)",
            (task_name, time_status, minutes_used, category, date_added)
        )
        db.commit()
        flash('Task to Check saved successfully!', 'success')
        return redirect(url_for('add_task_to_check'))

@app.route('/update_todo_status/<int:todo_id>', methods=['POST'])
@login_required
def update_todo_status(todo_id):
    new_status = request.form.get('status')
    if new_status in ['pending', 'complete']:
        db = get_db()
        db.execute("UPDATE todos_tomorrow SET status = ? WHERE id = ?", (new_status, todo_id))
        db.commit()
        flash(f'To-Do status updated!', 'success')
    return redirect(url_for('index'))

@app.route('/update_task_status/<int:task_id>', methods=['POST'])
@login_required
def update_task_status(task_id):
    new_status = request.form.get('status')
    if new_status in ['pending', 'complete']:
        db = get_db()
        db.execute("UPDATE tasks_to_check SET time_status = ? WHERE id = ?", (new_status, task_id))
        db.commit()
        flash(f'Task to Check status updated!', 'success')
    return redirect(url_for('index'))
@app.route('/principles')

@login_required
def view_principles():
    db = get_db()
    principles = db.execute("SELECT * FROM principles ORDER BY id").fetchall()
    return render_template('principles.html', principles=principles)

@app.route('/add_principle', methods=['GET', 'POST'])
@login_required
def add_principle():
    if request.method == 'POST':
        principle_text = request.form['principle_text']

        db = get_db()
        db.execute(
            "INSERT INTO principles (principle_text) VALUES (?)",
            (principle_text,)
        )
        db.commit()
        flash('New principle added successfully!', 'success')
        return redirect(url_for('view_principles'))

    return render_template('add_principle.html')


@app.route('/add_quote', methods=['GET', 'POST'])
@login_required
def add_quote():
    if request.method == 'POST':
        quote_text = request.form['quote_text']
        author = request.form['author']

        db = get_db()
        db.execute(
            "INSERT INTO quotes (quote, author) VALUES (?, ?)",
            (quote_text, author)
        )
        db.commit()
        flash('New quote added successfully!', 'success')
        return redirect(url_for('view_entries'))

    return render_template('add_quote.html')

@app.route('/delete_principle/<int:id>', methods=['POST'])
@login_required 
def delete_principle(id):
    db = get_db()
    # Ensure only the logged-in user can delete their own principle
    db.execute('DELETE FROM principles WHERE id = ? AND user_id = ?',(id, g.user['id']))
    db.commit()              
    flash('Principle successfully removed!')
    return redirect(url_for('principles.html')) # Change 'principles_page' to your actual principles route name

@app.route('/complete_habit/<int:habit_id>', methods=['POST'])
@login_required
def complete_habit(habit_id):
    db = get_db()
    today = datetime.date.today().isoformat()
    user_id = g.user['id']
    
    # Check if the habit is ALREADY completed today to prevent duplicates
    existing = db.execute(
        'SELECT id FROM habit_completion WHERE habit_id = ? AND user_id = ? AND date = ?',
        (habit_id, user_id, today)
    ).fetchone()

    if not existing:
        # Insert the completion record
        db.execute(
            'INSERT INTO habit_completion (user_id, habit_id, date) VALUES (?, ?, ?)',
            (user_id, habit_id, today)
        )
        db.commit()
        flash('Habit marked as complete!')
    else:
        flash('Habit was already completed today.')

    return redirect(url_for('index')) # Or your homepage route

if __name__ == '__main__':
    app.run(host='0.0.0.0',debug=True)
