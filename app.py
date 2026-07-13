import os
import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.utils import secure_filename
import mysql.connector

# Initialize Flask app
app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'supersecret_jira_clone_key')

# Configuration for file uploads
UPLOAD_FOLDER = os.path.join(app.root_path, 'static', 'uploads')
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
# Limit upload sizes to 16MB
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

# Ensure static/uploads exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Database Connection Helper
def get_db_connection():
    return mysql.connector.connect(
        host=os.environ.get('MYSQL_HOST', 'localhost'),
        user=os.environ.get('MYSQL_USER', 'root'),
        password=os.environ.get('MYSQL_PASSWORD', 'smile123'),
        database=os.environ.get('MYSQL_DB', 'task_management_system')
    )

# One-time Database Initialization
def init_db():
    try:
        # Connect to MySQL server without selecting a database
        conn = mysql.connector.connect(
            host=os.environ.get('MYSQL_HOST', 'localhost'),
            user=os.environ.get('MYSQL_USER', 'root'),
            password=os.environ.get('MYSQL_PASSWORD', 'smile123')
        )
        cursor = conn.cursor()
        
        # Create database if not exists
        cursor.execute("CREATE DATABASE IF NOT EXISTS task_management_system;")
        cursor.execute("USE task_management_system;")
        
        # Read and execute schema.sql
        schema_path = os.path.join(os.path.dirname(__file__), 'schema.sql')
        if os.path.exists(schema_path):
            with open(schema_path, 'r', encoding='utf-8') as f:
                schema_sql = f.read()
            
            # Execute each statement separated by a semicolon
            # Remove empty strings to avoid execution errors
            statements = [stmt.strip() for stmt in schema_sql.split(';') if stmt.strip()]
            for stmt in statements:
                cursor.execute(stmt)
                
            conn.commit()
            print("Database checked, initialized, and seeded successfully.")
        else:
            print("Warning: schema.sql not found at startup.")
            
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Error during database initialization: {e}")
        print("Please ensure MySQL is running on localhost with root user and no password.")

# Route Protection Decorators
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please log in to access this page.", "error")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please log in to access this page.", "error")
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            flash("Access denied. Admin privileges required.", "error")
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

# Context Processor for Nav bar Notification Badges
@app.context_processor
def inject_notifications_count():
    if 'user_id' in session:
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                "SELECT COUNT(*) as count FROM notifications WHERE user_id = %s AND is_read = FALSE",
                (session['user_id'],)
            )
            res = cursor.fetchone()
            cursor.close()
            conn.close()
            return dict(unread_notifications_count=res['count'] if res else 0)
        except Exception:
            return dict(unread_notifications_count=0)
    return dict(unread_notifications_count=0)

# ==================== MODULE 1: AUTHENTICATION ====================

@app.route('/', methods=['GET', 'POST'])
def login():
    # If user already logged in, redirect to dashboard
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)
            # Fetch user matching username
            cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
            user = cursor.fetchone()
            cursor.close()
            conn.close()
            
            # Direct text password comparison (as requested)
            if user and user['password'] == password:
                session['user_id'] = user['id']
                session['username'] = user['username']
                session['role'] = user['role']
                flash(f"Welcome back, {user['full_name']}!", "success")
                return redirect(url_for('dashboard'))
            else:
                flash("Invalid Username or Password", "error")
        except Exception as e:
            flash(f"Database error: {e}", "error")
            
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        full_name = request.form.get('full_name')
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)
            
            # Check if username already exists
            cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
            existing_user = cursor.fetchone()
            
            if existing_user:
                flash("Username already exists!", "error")
                cursor.close()
                conn.close()
                return render_template('register.html')
                
            # Insert new user with default role 'user'
            cursor.execute(
                "INSERT INTO users (full_name, username, email, password, role) VALUES (%s, %s, %s, %s, 'user')",
                (full_name, username, email, password)
            )
            conn.commit()
            cursor.close()
            conn.close()
            
            flash("Registration successful! Please log in.", "success")
            return redirect(url_for('login'))
        except Exception as e:
            flash(f"Database error: {e}", "error")
            
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out successfully.", "success")
    return redirect(url_for('login'))

# ==================== MODULE 2: DASHBOARD & CREATION ====================

@app.route('/dashboard')
@login_required
def dashboard():
    user_id = session['user_id']
    stats = {}
    recent_projects = []
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # 1. Assigned Tasks Count
        cursor.execute("SELECT COUNT(*) as count FROM tasks WHERE assigned_to = %s", (user_id,))
        stats['tasks_count'] = cursor.fetchone()['count']
        
        # 2. Completed Tasks Count
        cursor.execute("SELECT COUNT(*) as count FROM tasks WHERE assigned_to = %s AND status = 'Completed'", (user_id,))
        stats['completed_count'] = cursor.fetchone()['count']
        
        # 3. Overdue Tasks Count (not completed and due date passed)
        cursor.execute("SELECT COUNT(*) as count FROM tasks WHERE assigned_to = %s AND status != 'Completed' AND due_date < CURDATE()", (user_id,))
        stats['overdue_count'] = cursor.fetchone()['count']
        
        # 4. Total projects count created by user
        cursor.execute("SELECT COUNT(*) as count FROM projects WHERE created_by = %s", (user_id,))
        stats['projects_count'] = cursor.fetchone()['count']
        
        # 5. Get recent projects created by user
        cursor.execute(
            "SELECT * FROM projects WHERE created_by = %s ORDER BY created_at DESC LIMIT 5",
            (user_id,)
        )
        recent_projects = cursor.fetchall()
        
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error loading dashboard metrics: {e}", "error")
        stats = {'tasks_count': 0, 'completed_count': 0, 'overdue_count': 0, 'projects_count': 0}
        
    return render_template('dashboard.html', stats=stats, recent_projects=recent_projects)

@app.route('/create_project', methods=['GET', 'POST'])
@login_required
def create_project():
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        user_id = session['user_id']
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO projects (title, description, created_by) VALUES (%s, %s, %s)",
                (title, description, user_id)
            )
            conn.commit()
            cursor.close()
            conn.close()
            
            flash("Project created successfully!", "success")
            return redirect(url_for('dashboard'))
        except Exception as e:
            flash(f"Error creating project: {e}", "error")
            
    return render_template('create_project.html')

@app.route('/create_task', methods=['GET', 'POST'])
@login_required
def create_task():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Fetch all projects and all users for select dropdowns
        cursor.execute("SELECT id, title FROM projects ORDER BY title ASC")
        projects = cursor.fetchall()
        
        cursor.execute("SELECT id, full_name, username FROM users ORDER BY full_name ASC")
        users = cursor.fetchall()
        
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error loading setup data: {e}", "error")
        projects = []
        users = []
        
    # Support pre-selection of project if project_id is passed in arguments
    selected_project_id = request.args.get('project_id', type=int)
    
    if request.method == 'POST':
        project_id = request.form.get('project_id')
        title = request.form.get('title')
        description = request.form.get('description')
        due_date = request.form.get('due_date')
        priority = request.form.get('priority')
        assigned_to = request.form.get('assigned_to')
        creator_id = session['user_id']
        
        # Handle optional file upload
        filename = None
        if 'attachment' in request.files:
            file = request.files['attachment']
            if file and file.filename != '':
                filename = secure_filename(file.filename)
                # Save attachment to static/uploads
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Insert task (Default status Pending)
            cursor.execute(
                """INSERT INTO tasks (project_id, title, description, due_date, priority, status, assigned_to, created_by, attachment) 
                   VALUES (%s, %s, %s, %s, %s, 'Pending', %s, %s, %s)""",
                (project_id, title, description, due_date, priority, assigned_to, creator_id, filename)
            )
            
            # Create a notification if assigned to someone else
            if int(assigned_to) != creator_id:
                notif_msg = f"New task '{title}' has been assigned to you by @{session['username']}."
                cursor.execute(
                    "INSERT INTO notifications (user_id, message) VALUES (%s, %s)",
                    (assigned_to, notif_msg)
                )
                
            conn.commit()
            cursor.close()
            conn.close()
            
            flash("Task created successfully!", "success")
            return redirect(url_for('my_tasks'))
        except Exception as e:
            flash(f"Error creating task: {e}", "error")
            
    return render_template('create_task.html', projects=projects, users=users, selected_project_id=selected_project_id)

# ==================== MODULE 3: TASK BROWSING & STATUS ====================

@app.route('/my_tasks')
@login_required
def my_tasks():
    user_id = session['user_id']
    tasks = []
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Fetch tasks assigned to or created by current user
        query = """
            SELECT t.*, p.title as project_title, 
                   u_assignee.full_name as assignee_name, u_assignee.username as assignee_username,
                   u_creator.full_name as creator_name, u_creator.username as creator_username
            FROM tasks t
            JOIN projects p ON t.project_id = p.id
            JOIN users u_assignee ON t.assigned_to = u_assignee.id
            JOIN users u_creator ON t.created_by = u_creator.id
            WHERE t.assigned_to = %s OR t.created_by = %s
            ORDER BY t.due_date ASC
        """
        cursor.execute(query, (user_id, user_id))
        tasks = cursor.fetchall()
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error loading tasks: {e}", "error")
        
    return render_template('my_tasks.html', tasks=tasks, today=datetime.date.today())

@app.route('/task/<int:task_id>')
@login_required
def task_detail(task_id):
    task = None
    comments = []
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Fetch task details with joins
        query = """
            SELECT t.*, p.title as project_title,
                   u_assignee.full_name as assignee_name, u_assignee.username as assignee_username,
                   u_creator.full_name as creator_name, u_creator.username as creator_username
            FROM tasks t
            JOIN projects p ON t.project_id = p.id
            JOIN users u_assignee ON t.assigned_to = u_assignee.id
            JOIN users u_creator ON t.created_by = u_creator.id
            WHERE t.id = %s
        """
        cursor.execute(query, (task_id,))
        task = cursor.fetchone()
        
        if not task:
            flash("Task not found.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('my_tasks'))
            
        # Fetch comments for this task
        cursor.execute(
            """SELECT c.*, u.full_name as author_name, u.username as author_username 
               FROM comments c 
               JOIN users u ON c.user_id = u.id 
               WHERE c.task_id = %s 
               ORDER BY c.created_at ASC""",
            (task_id,)
        )
        comments = cursor.fetchall()
        
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error fetching task details: {e}", "error")
        return redirect(url_for('my_tasks'))
        
    return render_template('task_detail.html', task=task, comments=comments, today=datetime.date.today())

@app.route('/update_status/<int:task_id>', methods=['POST'])
@login_required
def update_status(task_id):
    new_status = request.form.get('status')
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Verify the task exists
        cursor.execute("SELECT assigned_to, title FROM tasks WHERE id = %s", (task_id,))
        task = cursor.fetchone()
        
        if not task:
            flash("Task not found.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('my_tasks'))
            
        # Security check: only the assignee is allowed to change status
        if task['assigned_to'] != session['user_id']:
            flash("Action denied. You can only update the status of tasks assigned to you.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('task_detail', task_id=task_id))
            
        # Update task status
        cursor.execute(
            "UPDATE tasks SET status = %s WHERE id = %s",
            (new_status, task_id)
        )
        conn.commit()
        cursor.close()
        conn.close()
        
        flash(f"Status of '{task['title']}' updated to '{new_status}'.", "success")
    except Exception as e:
        flash(f"Error updating task status: {e}", "error")
        
    return redirect(url_for('task_detail', task_id=task_id))

# ==================== MODULE 4: COMMENTS & NOTIFICATIONS ====================

@app.route('/add_comment/<int:task_id>', methods=['POST'])
@login_required
def add_comment(task_id):
    comment_text = request.form.get('comment_text')
    user_id = session['user_id']
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Fetch task to know creator and assignee
        cursor.execute("SELECT title, created_by, assigned_to FROM tasks WHERE id = %s", (task_id,))
        task = cursor.fetchone()
        
        if not task:
            flash("Task not found.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('my_tasks'))
            
        # Insert Comment
        cursor.execute(
            "INSERT INTO comments (task_id, user_id, comment_text) VALUES (%s, %s, %s)",
            (task_id, user_id, comment_text)
        )
        
        # Determine whom to notify:
        # Notify the other party on the task. Never notify the commenter themselves.
        recipient_ids = []
        if user_id == task['created_by']:
            # Commenter is creator -> notify assignee
            recipient_ids.append(task['assigned_to'])
        elif user_id == task['assigned_to']:
            # Commenter is assignee -> notify creator
            recipient_ids.append(task['created_by'])
        else:
            # Commenter is a third party (e.g. administrator) -> notify both assignee and creator
            recipient_ids.append(task['assigned_to'])
            recipient_ids.append(task['created_by'])
            
        # De-duplicate and remove the commenter from receiving notification
        recipient_ids = list(set(recipient_ids))
        if user_id in recipient_ids:
            recipient_ids.remove(user_id)
            
        for recipient_id in recipient_ids:
            notif_msg = f"New comment on task '{task['title']}' by @{session['username']}."
            cursor.execute(
                "INSERT INTO notifications (user_id, message) VALUES (%s, %s)",
                (recipient_id, notif_msg)
            )
            
        conn.commit()
        cursor.close()
        conn.close()
        
        flash("Comment added successfully!", "success")
    except Exception as e:
        flash(f"Error adding comment: {e}", "error")
        
    return redirect(url_for('task_detail', task_id=task_id))

@app.route('/notifications')
@login_required
def notifications():
    user_id = session['user_id']
    notifs = []
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # 1. Fetch user notifications, most recent first
        cursor.execute(
            "SELECT * FROM notifications WHERE user_id = %s ORDER BY created_at DESC",
            (user_id,)
        )
        notifs = cursor.fetchall()
        
        # 2. Mark fetched notifications as read
        cursor.execute(
            "UPDATE notifications SET is_read = TRUE WHERE user_id = %s",
            (user_id,)
        )
        conn.commit()
        
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error loading notifications: {e}", "error")
        
    return render_template('notifications.html', notifications=notifs)

# ==================== MODULE 5: ADMIN PANEL ====================

@app.route('/admin')
@admin_required
def admin():
    stats = {}
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Total Users
        cursor.execute("SELECT COUNT(*) as count FROM users")
        stats['users_count'] = cursor.fetchone()['count']
        
        # Total Projects
        cursor.execute("SELECT COUNT(*) as count FROM projects")
        stats['projects_count'] = cursor.fetchone()['count']
        
        # Total Tasks
        cursor.execute("SELECT COUNT(*) as count FROM tasks")
        stats['tasks_count'] = cursor.fetchone()['count']
        
        # Overdue Tasks (total system-wide)
        cursor.execute("SELECT COUNT(*) as count FROM tasks WHERE status != 'Completed' AND due_date < CURDATE()")
        stats['overdue_count'] = cursor.fetchone()['count']
        
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error loading admin metrics: {e}", "error")
        stats = {'users_count': 0, 'projects_count': 0, 'tasks_count': 0, 'overdue_count': 0}
        
    return render_template('admin.html', stats=stats)

@app.route('/admin_projects')
@admin_required
def admin_projects():
    projects = []
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute(
            """SELECT p.*, u.full_name as creator_name, u.username as creator_username 
               FROM projects p 
               JOIN users u ON p.created_by = u.id 
               ORDER BY p.created_at DESC"""
        )
        projects = cursor.fetchall()
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error loading system projects: {e}", "error")
        
    return render_template('admin_projects.html', projects=projects)

@app.route('/admin_tasks')
@admin_required
def admin_tasks():
    tasks = []
    users = []
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Fetch all tasks in the system
        cursor.execute(
            """SELECT t.*, p.title as project_title, u.full_name as assignee_name, u.username as assignee_username
               FROM tasks t
               JOIN projects p ON t.project_id = p.id
               JOIN users u ON t.assigned_to = u.id
               ORDER BY t.created_at DESC"""
        )
        tasks = cursor.fetchall()
        
        # Fetch all users for reassignment dropdowns
        cursor.execute("SELECT id, full_name, username FROM users ORDER BY full_name ASC")
        users = cursor.fetchall()
        
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error loading system tasks: {e}", "error")
        
    return render_template('admin_tasks.html', tasks=tasks, users=users, today=datetime.date.today())

@app.route('/reassign_task/<int:task_id>', methods=['POST'])
@admin_required
def reassign_task(task_id):
    new_assignee_id = request.form.get('assigned_to')
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Get task details
        cursor.execute("SELECT title, assigned_to FROM tasks WHERE id = %s", (task_id,))
        task = cursor.fetchone()
        
        if not task:
            flash("Task not found.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('admin_tasks'))
            
        # Update assignee
        cursor.execute(
            "UPDATE tasks SET assigned_to = %s WHERE id = %s",
            (new_assignee_id, task_id)
        )
        
        # Create notification for newly assigned user (if changed)
        if int(new_assignee_id) != task['assigned_to']:
            notif_msg = f"Task '{task['title']}' has been reassigned to you by Administrator @{session['username']}."
            cursor.execute(
                "INSERT INTO notifications (user_id, message) VALUES (%s, %s)",
                (new_assignee_id, notif_msg)
            )
            
        conn.commit()
        cursor.close()
        conn.close()
        
        flash("Task reassigned successfully.", "success")
    except Exception as e:
        flash(f"Error reassigning task: {e}", "error")
        
    return redirect(url_for('admin_tasks'))

@app.route('/admin_users')
@admin_required
def admin_users():
    users = []
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users ORDER BY created_at DESC")
        users = cursor.fetchall()
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error loading users directory: {e}", "error")
        
    return render_template('admin_users.html', users=users)

@app.route('/delete_project/<int:project_id>')
@admin_required
def delete_project(project_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Fetch project details to flash name
        cursor.execute("SELECT title FROM projects WHERE id = %s", (project_id,))
        project = cursor.fetchone()
        
        if project:
            # Delete query
            cursor.execute("DELETE FROM projects WHERE id = %s", (project_id,))
            conn.commit()
            flash(f"Project '{project['title']}' deleted successfully.", "success")
        else:
            flash("Project not found.", "error")
            
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error deleting project: {e}", "error")
        
    return redirect(url_for('admin_projects'))

@app.route('/delete_task/<int:task_id>')
@admin_required
def delete_task(task_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Fetch task details
        cursor.execute("SELECT title FROM tasks WHERE id = %s", (task_id,))
        task = cursor.fetchone()
        
        if task:
            cursor.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
            conn.commit()
            flash(f"Task '{task['title']}' deleted successfully.", "success")
        else:
            flash("Task not found.", "error")
            
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error deleting task: {e}", "error")
        
    return redirect(url_for('admin_tasks'))

@app.route('/delete_user/<int:user_id>')
@admin_required
def delete_user(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Check if the user is an admin first
        cursor.execute("SELECT full_name, role FROM users WHERE id = %s", (user_id,))
        user = cursor.fetchone()
        
        if not user:
            flash("User not found.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('admin_users'))
            
        if user['role'] == 'admin':
            flash("Action blocked: Admin accounts are protected.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('admin_users'))
            
        # SQL-level exclusion check: WHERE role != 'admin'
        cursor.execute("DELETE FROM users WHERE id = %s AND role != 'admin'", (user_id,))
        conn.commit()
        
        if cursor.rowcount > 0:
            flash(f"User account for '{user['full_name']}' deleted successfully.", "success")
        else:
            flash("Failed to delete user account.", "error")
            
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f"Error deleting user: {e}", "error")
        
    return redirect(url_for('admin_users'))

# Run database checks & initialize at startup
init_db()

# Start application server
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
