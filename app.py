from flask import Flask, render_template, request, redirect, url_for, flash, Response, jsonify, session
import sqlite3
import os
import csv
import io
from dotenv import load_dotenv
from datetime import date, datetime, timedelta
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

load_dotenv()

app = Flask(__name__)

app.secret_key = os.environ.get('MY_SECRET_KEY')

fillDailyWidth = 0
fillWeeklyWidth = 0

def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login_page"))
        
        result = func(*args, **kwargs)

        return result
    return wrapper

@app.route("/")
@login_required
def home():

    user_id = session["user_id"]

    weekly_data = {}

    for i in range(6, -1, -1):
        date_string = (date.today() - timedelta(days=i)).strftime("%Y-%m-%d")
        weekly_data[date_string] = 0

    with sqlite3.connect("focus.db") as connection:
        connection.row_factory = sqlite3.Row
        cursor = connection.cursor()

        cursor.execute("SELECT * FROM sessions WHERE user_id = ? ORDER BY s_date DESC LIMIT 10 OFFSET 0", (user_id,))

        rows = cursor.fetchall()

        cursor.execute("SELECT SUM(duration) AS total_duration FROM sessions WHERE user_id = ?", (user_id,))
        sum_row = cursor.fetchone()

        total_duration = round(sum_row["total_duration"] / 60, 1) if sum_row["total_duration"] else 0

        today_date = date.today().isoformat()
        cursor.execute("SELECT SUM(duration) AS daily_total_duration FROM sessions WHERE s_date = ? AND user_id = ?", (today_date, user_id))
        daily_sum_row= cursor.fetchone()

        seven_days_ago = (date.today() - timedelta(days=6)).strftime("%Y-%m-%d")
        cursor.execute("SELECT SUM(duration) AS weekly_total_duration FROM sessions WHERE s_date >= ? AND user_id = ?", (seven_days_ago, user_id))
        weekly_sum_row = cursor.fetchone()

        total_daily_duration = round(daily_sum_row["daily_total_duration"] / 60, 1) if daily_sum_row["daily_total_duration"] else 0

        total_weekly_duration = round(weekly_sum_row["weekly_total_duration"]  / 60, 1) if weekly_sum_row["weekly_total_duration"] else 0

        # fetch_target_hours_query = "SELECT daily_goal FROM study_goal"
        cursor.execute("SELECT daily_goal, weekly_goal FROM study_goal WHERE user_id = ?", (user_id,))
        goal_row = cursor.fetchone()

        if not goal_row:
            goal_row = [4, 25]

        cursor.execute("SELECT DISTINCT s_date FROM sessions WHERE user_id = ? ORDER BY s_date DESC", (user_id,))
        streak_data = [row[0] for row in cursor.fetchall()]

        current_streak = calculate_streak(streak_data)

        cursor.execute("SELECT s_date, SUM(duration) AS total_day_duration FROM sessions WHERE s_date >= ? AND user_id = ? GROUP BY s_date ORDER BY s_date ASC", (seven_days_ago, user_id))
        raw_chart_data = cursor.fetchall()


        cursor.execute("SELECT title, SUM(duration) FROM sessions WHERE user_id = ? GROUP BY title ORDER BY SUM(duration) DESC", (user_id,))
        grouped_by_title_data = cursor.fetchall()

        group_titles = [row[0] for row in grouped_by_title_data]
        group_durations = [row[1] for row in grouped_by_title_data]


        # calculated hours / inputted hours
        # c/i * 100
        
        if goal_row[0] and total_daily_duration:
            fillDailyWidth = (total_daily_duration / goal_row[0]) * 100
        else:
            fillDailyWidth = 0

        if goal_row[1] and total_weekly_duration:
            fillWeeklyWidth = (total_weekly_duration / goal_row[1]) * 100
        else:
            fillWeeklyWidth = 0

        for row in raw_chart_data:
            db_date = row[0]
            db_duration = row[1]

            if db_date in weekly_data:
                weekly_data[db_date] = db_duration

        chart_dates = [datetime.strptime(date_str, "%Y-%m-%d").strftime("%a") for date_str in  weekly_data.keys()]
        chart_durations = list(weekly_data.values())
        
        return render_template("dashboard.html", sessions=rows, total_duration=total_duration, total_daily_duration=total_daily_duration, total_weekly_duration=total_weekly_duration, target_daily_hours=goal_row[0], target_weekly_hours=goal_row[1], dailyWidthValue=fillDailyWidth, weeklyWidthValue=fillWeeklyWidth, chart_dates=chart_dates, chart_durations=chart_durations, current_streak=current_streak, group_titles=group_titles, group_durations=group_durations)


@app.route("/login", methods=["GET", "POST"])
def login_page():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password")

        with sqlite3.connect("focus.db") as connection:
            connection.row_factory = sqlite3.Row
            cursor = connection.cursor()

            cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
            row = cursor.fetchone()

            if row and check_password_hash(row["password_hash"], password):
                session["user_id"] = row["id"]
                session["user_name"] = row["full_name"]
                return redirect(url_for("home"))

            flash("The email or password is incorrect.", "error")

            return redirect(url_for("login_page"))
    return render_template("login.html")

@app.route("/signup", methods=["GET", "POST"])
def signup_page():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        full_name = request.form.get("full_name")
        password = generate_password_hash(request.form.get("password"))

        with sqlite3.connect("focus.db") as connection:
            cursor = connection.cursor()

            add_query = "INSERT INTO users (email, full_name, password_hash) VALUES (?, ?, ?)"

            try:
                cursor.execute(add_query, (email, full_name, password))
                new_user_id = cursor.lastrowid
                cursor.execute("INSERT INTO study_goal (daily_goal, weekly_goal, user_id) VALUES (?, ?, ?)", (4, 25, new_user_id))
                
                session["user_id"] = new_user_id
                session["user_name"] = full_name
            except sqlite3.IntegrityError:
                flash("An account with that email already exists", "error")

                return redirect(url_for('signup_page'))

        return redirect(url_for('home'))

    return render_template("signup.html")

@app.route('/logout', methods=["GET"])
def logout():
    session.clear()
    return redirect(url_for("login_page"))

@app.route("/log", methods=["GET"])
@login_required
def log_page():
    return render_template("log.html")

@app.route("/goals", methods=["GET"])
@login_required
def goals_page():
    return render_template("goals.html")

@app.route("/pomodoro", methods=["GET"])
@login_required
def pomodoro_page():
    current_streak = get_streak(session["user_id"])

    return render_template("pomodoro.html", current_streak=current_streak)

@app.route("/analytics", methods=["GET", "POST"])
@login_required
def analytics_page():
    current_streak = get_streak(session["user_id"])

    with sqlite3.connect("focus.db") as connection:
        connection.row_factory = sqlite3.Row
        cursor = connection.cursor()

        seven_days_ago = (date.today() - timedelta(days=6)).strftime("%Y-%m-%d")
        cursor.execute("SELECT SUM(duration) AS weekly_total_duration FROM sessions WHERE s_date >= ? AND user_id = ?", (seven_days_ago, session["user_id"]))
        weekly_sum_row = cursor.fetchone()

        today_date = date.today().strftime("%Y-%m-%d")
        cursor.execute("SELECT SUM(duration) AS total_daily_duration FROM sessions WHERE s_date >= ? AND user_id = ?", (today_date, session["user_id"]))
        daily_sum_row = cursor.fetchone()

        cursor.execute("SELECT SUM(duration) AS total_duration FROM sessions WHERE user_id = ?", (session["user_id"],))
        sum_row = cursor.fetchone()


        total_duration = round(sum_row["total_duration"] / 60, 1) if sum_row["total_duration"] else 0
        total_daily_duration = round(daily_sum_row["total_daily_duration"] / 60, 1) if daily_sum_row["total_daily_duration"] else 0
        total_weekly_duration = round(weekly_sum_row["weekly_total_duration"] / 60, 1) if weekly_sum_row["weekly_total_duration"] else 0
        total_weekly_minutes = weekly_sum_row["weekly_total_duration"] if weekly_sum_row["weekly_total_duration"] else 0

        cursor.execute("SELECT daily_goal, weekly_goal FROM study_goal WHERE user_id = ?", (session["user_id"],))
        goal_row = cursor.fetchone()

        cursor.execute("SELECT COUNT(DISTINCT title) from sessions WHERE user_id = ? AND s_date >= ?", (session["user_id"], seven_days_ago))
        num_session_rows = cursor.fetchone()[0]

        if request.method == "POST":
            cursor.execute("SELECT title, SUM(duration) FROM sessions WHERE user_id = ? AND s_date >= ? GROUP BY title ORDER BY SUM(duration) DESC", (session["user_id"], today_date))
            courses_row = cursor.fetchall()
        else:
            cursor.execute("SELECT title, SUM(duration) FROM sessions WHERE user_id = ? AND s_date >= ? GROUP BY title ORDER BY SUM(duration) DESC", (session["user_id"], seven_days_ago))
            courses_row = cursor.fetchall()

        highest = courses_row[0][1] if courses_row else 0

        coursesList = []

        colours = ["#8B5CF6", "#06B6D4", "#7C8DB5"]

        for i, (course_title, course_duration) in enumerate(courses_row):
            coursesList.append({
                "name": course_title,
                "duration": course_duration,
                "percent": round(course_duration / highest * 100) if highest else 0,
                "colour": colours[ i % len(colours)],
                "share": round(course_duration / total_weekly_minutes * 100)
            })

        if not goal_row:
            goal_row = [4, 25]

        daily_goal_num =    goal_row[0]
        weekly_goal_num = goal_row[1]

        weekly_percent = round((total_weekly_duration / weekly_goal_num) * 100) if weekly_goal_num else 0
        weekly_bar = min(weekly_percent, 100)

        today = date.today()
        weekStart = date.today() - timedelta(days=6)

        week_label = weekStart.strftime("%b %-d, %Y") + " - " + today.strftime("%b %-d, %Y")

        hours_to_go = max(0, round(weekly_goal_num - total_weekly_duration, 1))

    return render_template("analytics.html", current_streak=current_streak, total_weekly_duration=total_weekly_duration, total_daily_duration=total_daily_duration, total_duration=total_duration, daily_goal_num=daily_goal_num, weekly_goal_num=weekly_goal_num, num_session_rows=num_session_rows, weekly_percent=weekly_percent, weekly_bar=weekly_bar, week_label=week_label, coursesList=coursesList, hours_to_go=hours_to_go)

@app.route("/add", methods=["POST"])
@login_required
def add_session():
    session_title = request.form.get("title")
    session_duration = request.form.get("duration")
    session_date = request.form.get("date")
    session_time = request.form.get("time")
    session_notes = request.form.get("notes")

    # if session_duration == "":

    if not session_date:
        session_date = date.today().isoformat()

    if not session_time:
        now = datetime.now()
        session_time = now.strftime("%H:%M")

    with sqlite3.connect("focus.db") as connection:
        cursor = connection.cursor()

        add_query = "INSERT INTO sessions (title, s_date, duration, notes, user_id) VALUES (?, ?, ?, ?, ?)"
        
        cursor.execute(add_query, (session_title, session_date, session_duration, session_notes, session["user_id"]))
        connection.commit()

    flash("Session added successfully", "success")
    return redirect(url_for('home'))
    #return f"Worked on {session_title} on this date: {session_date} at {session_time} for {session_duration}. Details: {session_notes}"


@app.route('/delete/<int:session_id>', methods=['POST'])
@login_required
def delete_session(session_id):
    user_id = session["user_id"]

    with sqlite3.connect("focus.db") as connection:
        cursor = connection.cursor()

        delete_query = "DELETE FROM sessions WHERE id = ? AND user_id = ?"

        cursor.execute(delete_query, (session_id, user_id))
        connection.commit()

    flash("Session deleted sucessfully", "error")
    return redirect(url_for('home'))

@app.route('/set_goal', methods=['POST'])
@login_required
def set_goal():
    type_of_goal = request.form.get("goal-duration")
    goal_value = request.form.get("goal-number")
    user_id = session["user_id"]

    with sqlite3.connect("focus.db") as connection:
        cursor = connection.cursor()

        if type_of_goal == "daily":
            add_query = "UPDATE study_goal SET daily_goal = ? WHERE user_id = ?"
        else:
            add_query = "UPDATE study_goal SET weekly_goal = ? WHERE user_id  = ?"

        cursor.execute(add_query, (goal_value, user_id))
    return redirect(request.referrer or url_for("home"))

@app.route("/edit/<int:session_id>", methods=["GET", "POST"])
@login_required
def edit_session(session_id):
    user_id = session["user_id"]

    if request.method == "GET":

        with sqlite3.connect("focus.db") as connection:
            connection.row_factory = sqlite3.Row
            cursor = connection.cursor()
            select_query = "SELECT * FROM sessions WHERE id = ? AND user_id = ?"
            cursor.execute(select_query, (session_id, user_id))

            row = cursor.fetchone()

        return render_template("log.html", study_session=row)
    
    session_title = request.form.get("title")
    session_duration = request.form.get("duration")
    session_date = request.form.get("date")
    session_time = request.form.get("time")
    session_notes = request.form.get("notes")

    if session_date == "":
        session_date = date.today().isoformat()
    
    if session_time == "":
        now = datetime.now()
        session_time = now.strftime("%H:%M")

    with sqlite3.connect("focus.db") as connection:
        cursor = connection.cursor()

        add_query = "UPDATE  sessions SET title = ?, duration = ?, s_date = ?, notes = ?  WHERE id = ? AND user_id = ?"
        cursor.execute(add_query, (session_title, session_duration, session_date, session_notes, session_id, user_id))

    return redirect(url_for("home"))

@app.route('/export')
@login_required
def export_data():
    user_id = session["user_id"]

    with sqlite3.connect("focus.db") as connection:
        cursor = connection.cursor()

        cursor.execute("SELECT title, duration, s_date, ' ' AS s_time, notes FROM sessions WHERE user_id = ? ORDER BY s_date DESC", (user_id,))
        sessions = cursor.fetchall()

        result = io.StringIO()
        writer = csv.writer(result)

        writer.writerow(['Session Name', 'Duration (mins)', 'Date', 'Time', 'Notes'])
        writer.writerows(sessions)

        response = Response(result.getvalue(), mimetype="text/csv")

        response.headers["Content-Disposition"] = "attachment; filename=study_tracker_export.csv"

        return response

@app.route("/import", methods=['POST'])
@login_required
def import_data():
    file = request.files.get("csv_file")

    if not file or not file.filename.endswith('.csv'):
        return redirect(url_for('home'))

    stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
    csv_reader = csv.reader(stream)

    next(csv_reader, None)

    with sqlite3.connect("focus.db") as connection:
        cursor = connection.cursor()

        for row in csv_reader:
            if len(row) == 5:
                title, duration, s_date, s_time, notes = row

                cursor.execute("SELECT id FROM sessions WHERE title = ? AND s_date = ? AND user_id", (title, s_date, session["user_id"]))

                if not cursor.fetchone():
                    cursor.execute("INSERT INTO sessions (title, s_date, duration, notes, user_id) VALUES (?, ?, ?, ?)", (title, s_date, duration, notes, session["user_id"]))

    return redirect(url_for('home'))

# function to calculate current streak
def calculate_streak(streak_data):
    current_day = datetime.now().date()
    streak = 0
    yesterday = current_day - timedelta(days=1)

    dates = [datetime.strptime(d, "%Y-%m-%d").date() for d in streak_data]

    if not dates:
        return 0

    if dates[0] == current_day:
        target_date = current_day
    elif dates[0] == yesterday:
        target_date = yesterday
    else:
        return 0

    for logged_date in dates:
        if logged_date == target_date:
            streak += 1

            target_date -= timedelta(days=1)
        else:
            break

    return streak

def get_streak(user_id):

    with sqlite3.connect("focus.db") as connection:
        cursor = connection.cursor()

        cursor.execute("SELECT DISTINCT s_date FROM sessions WHERE user_id = ? ORDER BY s_date DESC", (user_id,))
        dates = [row[0] for row in cursor.fetchall()]

    return calculate_streak(dates)