from flask import Flask, render_template, request, redirect, url_for, flash, Response, jsonify, session
import sqlite3
import os
import csv
import io
from dotenv import load_dotenv
from datetime import date, datetime, timedelta
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()

app = Flask(__name__)

app.secret_key = os.environ.get('MY_SECRET_KEY')

fillDailyWidth = 0
fillWeeklyWidth = 0

@app.route("/")
def home():

    weekly_data = {}

    for i in range(6, -1, -1):
        date_string = (date.today() - timedelta(days=i)).strftime("%Y-%m-%d")
        weekly_data[date_string] = 0

    with sqlite3.connect("focus.db") as connection:
        connection.row_factory = sqlite3.Row
        cursor = connection.cursor()

        cursor.execute("SELECT * FROM sessions ORDER BY s_date DESC LIMIT 10 OFFSET 0")

        rows = cursor.fetchall()

        cursor.execute("SELECT SUM(duration) AS total_duration FROM sessions")
        sum_row = cursor.fetchone()

        total_duration = round(sum_row["total_duration"] / 60, 1) if sum_row["total_duration"] else 0

        today_date = date.today().isoformat()
        cursor.execute("SELECT SUM(duration) AS daily_total_duration FROM sessions WHERE s_date = ?", (today_date,))
        daily_sum_row= cursor.fetchone()

        seven_days_ago = (date.today() - timedelta(days=7)).strftime("%Y-%m-%d")
        cursor.execute("SELECT SUM(duration) AS weekly_total_duration FROM sessions WHERE s_date >= ?", (seven_days_ago,))
        weekly_sum_row = cursor.fetchone()

        total_daily_duration = round(daily_sum_row["daily_total_duration"] / 60, 1) if daily_sum_row["daily_total_duration"] else 0

        total_weekly_duration = round(weekly_sum_row["weekly_total_duration"]  / 60, 1) if weekly_sum_row["weekly_total_duration"] else 0

        # fetch_target_hours_query = "SELECT daily_goal FROM study_goal"
        cursor.execute("SELECT daily_goal FROM study_goal")
        target_daily_hours = cursor.fetchone()[0]

        cursor.execute("SELECT weekly_goal FROM study_goal")
        target_weekly_hours = cursor.fetchone()[0]


        cursor.execute("SELECT DISTINCT s_date FROM sessions ORDER BY s_date DESC")
        streak_data = [row[0] for row in cursor.fetchall()]

        current_streak = calculate_streak(streak_data)

        cursor.execute("SELECT s_date, SUM(duration) AS total_day_duration FROM sessions WHERE s_date >= ? GROUP BY s_date ORDER BY s_date ASC", (seven_days_ago,))
        raw_chart_data = cursor.fetchall()


        cursor.execute("SELECT title, SUM(duration) FROM sessions GROUP BY title ORDER BY SUM(duration) DESC")
        grouped_by_title_data = cursor.fetchall()

        group_titles = [row[0] for row in grouped_by_title_data]
        group_durations = [row[1] for row in grouped_by_title_data]


        # calculated hours / inputted hours
        # c/i * 100
        
        if target_daily_hours and total_daily_duration:
            fillDailyWidth = (total_daily_duration / target_daily_hours) * 100
        else:
            fillDailyWidth = 0

        if target_weekly_hours and total_weekly_duration:
            fillWeeklyWidth = (total_weekly_duration / target_weekly_hours) * 100
        else:
            fillWeeklyWidth = 0

        for row in raw_chart_data:
            db_date = row[0]
            db_duration = row[1]

            if db_date in weekly_data:
                weekly_data[db_date] = db_duration

        chart_dates = [datetime.strptime(date_str, "%Y-%m-%d").strftime("%a") for date_str in  weekly_data.keys()]
        chart_durations = list(weekly_data.values())
        
        return render_template("dashboard.html", sessions=rows, total_duration=total_duration, total_daily_duration=total_daily_duration, total_weekly_duration=total_weekly_duration, target_daily_hours=target_daily_hours, target_weekly_hours=target_weekly_hours, dailyWidthValue=fillDailyWidth, weeklyWidthValue=fillWeeklyWidth, chart_dates=chart_dates, chart_durations=chart_durations, current_streak=current_streak, group_titles=group_titles, group_durations=group_durations)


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
    return redirect(url_for("login_page"))

@app.route("/log", methods=["GET"])
def log_page():
    return render_template("log.html")

@app.route("/goals", methods=["GET"])
def goals_page():
    return render_template("goals.html")

@app.route("/add", methods=["POST"])
def add_session():
    session_title = request.form.get("title")
    session_duration = request.form.get("duration")
    session_date = request.form.get("date")
    session_time = request.form.get("time")
    session_notes = request.form.get("notes")

    # if session_duration == "":

    if session_date == "":
        session_date = date.today().isoformat()

    if session_time == "":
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
def delete_session(session_id):
    with sqlite3.connect("focus.db") as connection:
        cursor = connection.cursor()

        delete_query = "DELETE FROM sessions WHERE id = ?"

        cursor.execute(delete_query, (session_id,))
        connection.commit()

    flash("Session deleted sucessfully", "error")
    return redirect(url_for('home'))

@app.route('/set_goal', methods=['POST'])
def set_goal():
    type_of_goal = request.form.get("goal-duration")
    goal_value = request.form.get("goal-number")

    with sqlite3.connect("focus.db") as connection:
        cursor = connection.cursor()

        if type_of_goal == "daily":
            add_query = "UPDATE study_goal SET daily_goal = ? WHERE id = 1"
        else:
            add_query = "UPDATE study_goal SET weekly_goal = ? WHERE id = 1"

        cursor.execute(add_query, (goal_value,))
    return redirect(request.referrer or url_for("home"))

@app.route("/edit/<int:session_id>", methods=["GET", "POST"])
def edit_session(session_id):
    if request.method == "GET":

        with sqlite3.connect("focus.db") as connection:
            connection.row_factory = sqlite3.Row
            cursor = connection.cursor()
            select_query = "SELECT * FROM sessions WHERE id = ?"
            cursor.execute(select_query, (session_id,))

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

        add_query = "UPDATE  sessions SET title = ?, duration = ?, s_date = ?, notes = ?  WHERE id = ?"
        cursor.execute(add_query, (session_title, session_duration, session_date, session_notes, session_id))

    return redirect(url_for("home"))

@app.route('/export')
def export_data():
    with sqlite3.connect("focus.db") as connection:
        cursor = connection.cursor()

        cursor.execute("SELECT title, duration, s_date, duration, notes FROM sessions ORDER BY s_date DESC")
        sessions = cursor.fetchall()

        result = io.StringIO()
        writer = csv.writer(result)

        writer.writerow(['Session Name', 'Duration (mins)', 'Date', 'Time', 'Notes'])
        writer.writerows(sessions)

        response = Response(result.getvalue(), mimetype="text/csv")

        response.headers["Content-Disposition"] = "attachment; filename=study_tracker_export.csv"

        return response

@app.route("/import", methods=['POST'])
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

                cursor.execute("SELECT id FROM sessions WHERE title = ? AND s_date = ?", (title, s_date))

                if not cursor.fetchone():
                    cursor.execute("INSERT INTO sessions (title, s_date, duration, notes) VALUES (?, ?, ?, ?)", (title, s_date, duration, notes))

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

    