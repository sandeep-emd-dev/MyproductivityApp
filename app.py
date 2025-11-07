import sqlite3
from flask import Flask, render_template, request, g, redirect, url_for, flash
import os
from datetime import date, timedelta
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

def transfer_todos_for_today(user_id, today_date):
    """
    Move todos_tomorrow items that have date_added == today_date into tasks_to_check.
    Idempotent: will only transfer pending todos and then delete the original todo row.
    """
    db = get_db()

    rows = db.execute(
        "SELECT id, task, time, type_of_activity FROM todos_tomorrow "
        "WHERE user_id = ? AND date_added = ? AND status = ?",
        (user_id, today_date, 'pending')
    ).fetchall()

    if not rows:
        return

    for r in rows:
        task_name = r['task']
        # You might want to parse r['time'] into minutes_used if your time format is consistent.
        minutes_used = None
        category = r['type_of_activity'] or 'general'
        db.execute(
            "INSERT INTO tasks_to_check (user_id, task_name, time_status, minutes_used, category, date_added) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, task_name, 'pending', minutes_used, category, today_date)
        )
        # remove transferred todo so it doesn't show up again
        db.execute("DELETE FROM todos_tomorrow WHERE id = ?", (r['id'],))

    db.commit()


import click
@app.cli.command('init-db')
def init_db_command():
    """Clear existing data and create new tables from schema.sql."""
    init_db()
    click.echo('Initialized the database.')

class User(UserMixin):
    def __init__(self, id, username, password_hash):
        self.id = int(id)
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
    print(f"DEBUG:attempting to load user_id:{user_id}")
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
            
            # TEMPORARY DEBUG LINE
            print(f"DEBUG: Login successful for user ID: {user.id}. Is user authenticated? {user.is_authenticated}")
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
    today_date = datetime.date.today().isoformat()
    db = get_db()
    user_id = current_user.id

    # Transfer any todos that have become due today (idempotent)
    try:
        transfer_todos_for_today(user_id, today_date)
    except Exception as e:
        print(f"DEBUG: transfer_todos_for_today failed: {e}")

    # Random quote
    quote_data = db.execute("SELECT quote, author FROM quotes ORDER BY RANDOM() LIMIT 1").fetchone()

    # Todos scheduled for today (these are the "tomorrow" items that have date_added == today and are still pending)
    todos = db.execute(
        "SELECT * FROM todos_tomorrow WHERE date_added = ? AND user_id = ? AND status = ? ORDER BY priority",
        (today_date, user_id, 'pending')
    ).fetchall()

    # Upcoming todos: date > today
    upcoming_todos = db.execute(
        "SELECT * FROM todos_tomorrow WHERE user_id = ? AND date(date_added) > date(?) AND status = ? ORDER BY date_added",
        (user_id, today_date, 'pending')
    ).fetchall()

    # Tasks to check for today
    tasks_to_check = db.execute(
        "SELECT * FROM tasks_to_check WHERE date_added = ? AND user_id = ? ORDER BY minutes_used DESC",
        (today_date, user_id)
    ).fetchall()

    # Habits & completions (your existing logic)
    habits = db.execute('SELECT * FROM daily_habits WHERE user_id = ? ORDER BY type', (user_id,)).fetchall()
    completed_today = db.execute(
        'SELECT habit_id FROM habit_completion WHERE user_id = ? AND date = ?',
        (user_id, today_date)
    ).fetchall()
    completed_habit_ids = [c['habit_id'] for c in completed_today]
    habits_list_for_template = []
    for habit in habits:
        habit_dict = dict(habit)
        habit_dict['is_completed'] = habit_dict['id'] in completed_habit_ids
        habits_list_for_template.append(habit_dict)

    total_habits = len(habits_list_for_template)
    achieved_habits = len(completed_habit_ids)
    total_tasks_to_check = len(tasks_to_check)
    completed_tasks_to_check = sum(1 for task in tasks_to_check if task['time_status'] == 'complete')

    total_score = total_habits + total_tasks_to_check
    achieved_score = achieved_habits + completed_tasks_to_check

    return render_template('entry_form.html',
                           today_date=today_date,
                           todos=todos,
                           upcoming_todos=upcoming_todos,
                           tasks_to_check=tasks_to_check,
                           quote_data=quote_data,
                           habits=habits_list_for_template,
                           achieved=achieved_score,
                           total=total_score)


@app.route('/add_entry', methods=['POST'])
@login_required
def add_entry():
    if request.method == 'POST':
        entry_date = request.form['entry_date']
        form_todays_wins = request.form.get('todays_wins', '').strip()
        gratitude_moment = request.form.get('gratitude_moment', '').strip()
        learning_reflection = request.form.get('learning_reflection', '').strip()
        financial_checkin = request.form.get('financial_checkin', '').strip()
        user_id = current_user.id
        db = get_db()

        # Build generated summary from today's completed tasks and habits
        completed_tasks = db.execute(
            "SELECT task_name FROM tasks_to_check WHERE user_id = ? AND date_added = ? AND time_status = ?",
            (user_id, entry_date, 'complete')
        ).fetchall()
        completed_task_names = [t['task_name'] for t in completed_tasks]

        completed_habit_rows = db.execute(
            "SELECT dh.content FROM habit_completion hc "
            "JOIN daily_habits dh ON hc.habit_id = dh.id "
            "WHERE hc.user_id = ? AND hc.date = ?",
            (user_id, entry_date)
        ).fetchall()
        completed_habit_names = [h['content'] for h in completed_habit_rows]

        generated_parts = []
        if completed_task_names:
            # keep the list short if very long (optional)
            generated_parts.append("Tasks done: " + ", ".join(completed_task_names))
        if completed_habit_names:
            generated_parts.append("Habits done: " + ", ".join(completed_habit_names))

        generated_summary = " | ".join(generated_parts)

        # Decide final text for today's wins
        if form_todays_wins:
            if generated_summary:
                final_todays_wins = form_todays_wins + "\n\n(Things auto-detected: " + generated_summary + ")"
            else:
                final_todays_wins = form_todays_wins
        else:
            final_todays_wins = generated_summary or "No wins recorded. Add something you felt proud of!"

        try:
            db.execute(
                "INSERT INTO daily_entries (entry_date, todays_wins, gratitude_moment, learning_reflection, financial_checkin, user_id) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (entry_date, final_todays_wins, gratitude_moment, learning_reflection, financial_checkin, user_id)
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
    tomorrow_date = (date.today() + timedelta(days=1)).strftime('%Y-%m-%d')
    return render_template('add_todo.html', today_date=tomorrow_date)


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
        user_id = current_user.id
        db = get_db()
        db.execute(
            "INSERT INTO todos_tomorrow (task, time, type_of_activity, priority, status, date_added,user_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (task, time, type_of_activity, priority, status, date_added,user_id)
        )
        db.commit()
        flash('To-Do saved successfully!', 'success')
        return redirect(url_for('index'))

       # return redirect(url_for('add_todo'))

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
        user_id = current_user.id
        db = get_db()
        db.execute(
            "INSERT INTO tasks_to_check (task_name, time_status, minutes_used, category, date_added, user_id) VALUES (?, ?, ?, ?, ?, ?)",
            (task_name, time_status, minutes_used, category, date_added,user_id)
        )
        db.commit()
        flash('Task to Check saved successfully!', 'success')
        return redirect(url_for('add_task_to_check'))

@app.route('/update_todo_status/<int:todo_id>', methods=['POST'])
@login_required
def update_todo_status(todo_id):
    new_status = request.form.get('status')
    user_id = current_user.id
    if new_status in ['pending', 'complete']:
        db = get_db()
        db.execute("UPDATE todos_tomorrow SET status = ? WHERE id = ? AND user_id = ?", (new_status, todo_id, user_id))
        db.commit()
        flash(f'To-Do status updated!', 'success')
    return redirect(url_for('index'))

@app.route('/update_task_status/<int:task_id>', methods=['POST'])
@login_required
def update_task_status(task_id):
    new_status = request.form.get('status')
    user_id = current_user.id
    if new_status in ['pending', 'complete']:
        db = get_db()
        db.execute("UPDATE tasks_to_check SET time_status = ? WHERE id = ? AND user_id = ?", (new_status, task_id, user_id))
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
        user_id = current_user.id
        db = get_db()
        db.execute(
            "INSERT INTO principles (principle_text, user_id) VALUES (?, ?)",
            (principle_text, user_id)
        )
        db.commit()
        flash('New principle added successfully!', 'success')
        return redirect(url_for('view_principles'))

    return render_template('add_principle.html')

@app.route('/principles')
@login_required
def principles_page():
    db = get_db()
    principles = db.execute('SELECT * FROM principles WHERE user_id = ? ORDER BY id DESC', (current_user.id,)).fetchall()
    return render_template('principles.html', principles=principles)


@app.route('/delete_principle/<int:id>', methods=['POST'])
@login_required 
def delete_principle(id):
    db = get_db()
    
    # FIX: Use current_user.id
    db.execute('DELETE FROM principles WHERE id = ? AND user_id = ?', 
               (id, current_user.id))
    db.commit()
    
    flash('Principle successfully removed!', 'success')
    return redirect(url_for('view_principles'))

@app.route('/complete_habit/<int:habit_id>', methods=['POST'])
@login_required
def complete_habit(habit_id):
    db = get_db()
    today = datetime.date.today().isoformat()
    
    # FIX: Use current_user.id
    user_id = current_user.id
    
    # Check if the habit is ALREADY completed today to prevent duplicates
    existing = db.execute(
        'SELECT id FROM habit_completion WHERE habit_id = ? AND user_id = ? AND date = ?',
        (habit_id, user_id, today)
    ).fetchone()

    if not existing:
        db.execute(
            'INSERT INTO habit_completion (user_id, habit_id, date) VALUES (?, ?, ?)',
            (user_id, habit_id, today)
        )
        db.commit()
        flash('Habit marked as complete!', 'success')
    else:
        flash('Habit was already completed today.', 'info')

    return redirect(url_for('index'))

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
    
    
# --- Habit management UI ---

@app.route('/habits', methods=['GET'])
@login_required
def habits_page():
    db = get_db()
    habits = db.execute(
        'SELECT * FROM daily_habits WHERE user_id = ? ORDER BY type, id DESC',
        (current_user.id,)
    ).fetchall()
    return render_template('habits.html', habits=habits)

@app.route('/habits/add', methods=['POST'])
@login_required
def add_habit_ui():
    content = request.form.get('content', '').strip()
    habit_type = request.form.get('type', '').strip()  # optional
    if not content:
        flash('Please enter a habit name.', 'error')
        return redirect(url_for('habits_page'))

    db = get_db()
    db.execute(
        'INSERT INTO daily_habits (user_id, content, type) VALUES (?, ?, ?)',
        (current_user.id, content, habit_type or None)
    )
    db.commit()
    flash('Habit added!', 'success')
    return redirect(url_for('habits_page'))

@app.route('/habits/delete/<int:habit_id>', methods=['POST'])
@login_required
def delete_habit_ui(habit_id):
    db = get_db()
    # Only delete your own habit
    db.execute('DELETE FROM daily_habits WHERE id = ? AND user_id = ?', (habit_id, current_user.id))
    db.commit()
    flash('Habit removed.', 'success')
    return redirect(url_for('habits_page'))





if __name__ == '__main__':
    app.run(host='0.0.0.0',debug=True)
