from flask import Flask, redirect, flash, render_template, url_for, request
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import (LoginManager, login_user, logout_user, current_user, login_required, UserMixin)
from flask_wtf import FlaskForm
from wtforms import (BooleanField, PasswordField, StringField, SubmitField, TextAreaField, SelectMultipleField, SelectField)
from wtforms.validators import DataRequired, Email, Length
from wtforms import widgets
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date
import sqlalchemy as sa
import sqlalchemy.orm as so
import os

# Flask app and database setup
app = Flask(__name__)
basedir = os.path.abspath(os.path.dirname(__file__))
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(basedir, "app.db")  # SQLite database file
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = "you-will-never-guess"  # Used for sessions and forms

db = SQLAlchemy(app)
migrate = Migrate(app, db)

login = LoginManager(app)
login.login_view = "login"  # Redirect here if user tries to access @login_required pages

# Many to many table for following users
followers = db.Table(
    "followers",
    db.Column("follower_id", db.Integer, db.ForeignKey("user.id")),
    db.Column("followed_id", db.Integer, db.ForeignKey("user.id")),
)  # Rows in this table represent one user following another

# Many to many table for liking posts
likes = db.Table(
    "likes",
    db.Column("user_id", db.Integer, db.ForeignKey("user.id")),
    db.Column("post_id", db.Integer, db.ForeignKey("post.id")),
)  # Each row = a user liked a post

class User(UserMixin, db.Model):  # User session mixin makes login handling easy
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, index=True, nullable=False)  # Public name
    email = db.Column(db.String(120), unique=True, index=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    about_me = db.Column(db.String(140))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    posts = db.relationship("Post", backref="author", lazy="dynamic")  # User go to Posts relationship
    followed = db.relationship(  # Users the current user follows
        "User",
        secondary=followers,
        primaryjoin=(followers.c.follower_id == id),  # Link row where current user is follower
        secondaryjoin=(followers.c.followed_id == id),  # Link row where other user is followed
        backref=db.backref("followers", lazy="dynamic"),
        lazy="dynamic",
    )
    liked_posts = db.relationship(  # Posts user has liked
        "Post",
        secondary=likes,
        backref=db.backref("likers", lazy="dynamic"),
        lazy="dynamic",
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)  # Hash password when storing

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)  # Validate login attempt

    def follow(self, user):
        if not self.is_following(user):
            self.followed.append(user)  # Insert row in followers table

    def unfollow(self, user):
        if self.is_following(user):
            self.followed.remove(user)

    def is_following(self, user):
        # Checks followers pivot table for a matching row
        return self.followed.filter(followers.c.followed_id == user.id).count() > 0

    def like(self, post):
        if not self.has_liked(post):
            self.liked_posts.append(post)  # Add like relationship

    def unlike(self, post):
        if self.has_liked(post):
            self.liked_posts.remove(post)

    def has_liked(self, post):
        # Query pivot table for like entry
        return self.liked_posts.filter(likes.c.post_id == post.id).count() > 0

    def follower_count(self):
        return self.followers.count()  # How many follow this user

    def following_count(self):
        return self.followed.count()

    def __repr__(self):
        return f"<User {self.username}>"

class Habit(db.Model):  # The predefined list of habits
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)

class UserHabit(db.Model):  # Which habits a user is tracking
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    habit_id = db.Column(db.Integer, db.ForeignKey("habit.id"))
    user = db.relationship("User", backref=db.backref("user_habits", lazy="dynamic"))
    habit = db.relationship("Habit")

class HabitLog(db.Model):  # A record showing the user logged a habit today
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    habit_id = db.Column(db.Integer, db.ForeignKey("habit.id"))
    date = db.Column(db.Date, default=date.today)  # Used for daily streaks
    user = db.relationship("User", backref=db.backref("habit_logs", lazy="dynamic"))
    habit = db.relationship("Habit")

class Post(db.Model):  # Habit update posts users make
    id = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.String(280))  # Text of the post
    timestamp = db.Column(db.DateTime, index=True, default=datetime.utcnow)  # Sorted newest first
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    habit_id = db.Column(db.Integer, db.ForeignKey("habit.id"))  # Which habit it relates to
    share_count = db.Column(db.Integer, default=0)
    repost_count = db.Column(db.Integer, default=0)
    habit = db.relationship("Habit")
    comments = db.relationship("Comment", backref="post", lazy="dynamic")  # One to many relationship
    def like_count(self):
        return self.likers.count()  # Count likes using pivot table

class Comment(db.Model):  # Comments under a post (supports replies)
    id = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.String(280))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"))
    parent_id = db.Column(db.Integer, db.ForeignKey("comment.id"))  # Parent comment for threading replies
    user = db.relationship("User", backref=db.backref("comments", lazy="dynamic"))
    replies = db.relationship(  # Recursive relationship: comment to replies
        "Comment",
        backref=db.backref("parent", remote_side=[id]),  # Ensures SQLAlchemy knows parent is same table
        lazy="dynamic"
    )

def ensure_default_habits():  # Creates the 5 habits the first time the app runs
    defaults = ["Drink Water", "Workout", "Run", "Read", "Meditate"]
    for name in defaults:
        # Only create if missing, prevents duplicates
        if not Habit.query.filter_by(name=name).first():
            db.session.add(Habit(name=name))
    db.session.commit()

@login.user_loader  # Load logged-in users by ID
def load_user(user_id):
    return User.query.get(int(user_id))  # Needed for session persistence

# Forms used in templates

class LoginForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired()])
    password = PasswordField("Password", validators=[DataRequired()])
    remember_me = BooleanField("Remember Me")
    submit = SubmitField("Sign In")

class RegistrationForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(min=3, max=64)])
    email = StringField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=4)])
    submit = SubmitField("Register")

class PostForm(FlaskForm):
    body = TextAreaField("Describe your habit progress", validators=[DataRequired()])
    habit = SelectField("Which habit is this for?", coerce=int)  # Dropdown of user-selected habits
    submit = SubmitField("Post")

class CommentForm(FlaskForm):
    body = TextAreaField("Add a comment", validators=[DataRequired()])
    parent_id = StringField()  # Used only when replying to someone else
    submit = SubmitField("Comment")

class HabitSelectionForm(FlaskForm):
    habits = SelectMultipleField(  # Allows selecting multiple habits
        "Choose up to 3 habits",
        widget=widgets.ListWidget(prefix_label=False),
        option_widget=widgets.CheckboxInput(),
        coerce=int
    )
    submit = SubmitField("Save Habits")

@app.route("/")
@app.route("/feed")
@login_required
def index():
    ensure_default_habits()  # Makes sure the habit list exists
    user_habits = [uh.habit for uh in current_user.user_habits]  # What the user is tracking
    posts = Post.query.order_by(Post.timestamp.desc()).all()  # Load feed sorted newest to oldest
    comment_form = CommentForm()  # Shared form instance
    # Check if the user logged a habit today
    def has_logged_today(user, habit):
        today = datetime.utcnow().date()
        # Returns True only if a row exists for today's date
        return HabitLog.query.filter_by(user_id=user.id, habit_id=habit.id, date=today).first() is not None
    show_reminder = False
    if user_habits:  # Only check if user has selected habits
        for habit in user_habits:
            if not has_logged_today(current_user, habit):
                show_reminder = True  # Trigger reminder bubble
                reminder_habit = habit.name  # First habit not logged becomes reminder
                break
    return render_template(
        "index.html",
        posts=posts,
        show_reminder=show_reminder,
        reminder_habit=reminder_habit if show_reminder else None,
        comment_form=comment_form,
        Comment=Comment
    )

@app.route("/add_post", methods=["GET", "POST"])
@login_required
def add_post():
    form = PostForm()
    ensure_default_habits()
    # Only allow habits the user actually selected
    user_habits = [uh.habit for uh in current_user.user_habits]
    # Map habit objects to dropdown choices
    form.habit.choices = [(h.id, h.name) for h in user_habits]
    if form.validate_on_submit():
        habit = Habit.query.get(form.habit.data)  # Get habit tied to post
        post = Post(body=form.body.data, author=current_user, habit=habit)
        db.session.add(post)
        db.session.commit()
        flash("Habit post created!")
        return redirect(url_for("index"))
    return render_template("add_post.html", form=form)

@app.route("/user/<username>")
@login_required
def profile(username):
    user = User.query.filter_by(username=username).first_or_404()  # Load profile owner
    posts = user.posts.order_by(Post.timestamp.desc()).all()  # Show user's posts
    is_own = (user.id == current_user.id)  # Used to toggle "Edit Profile" button
    return render_template("profile.html", user_profile=user, posts=posts, is_own=is_own)

@app.route("/follow/<username>", methods=["POST"])
@login_required
def follow(username):
    user = User.query.filter_by(username=username).first_or_404()
    if user != current_user:  # Prevent following yourself
        current_user.follow(user)  # Add follow row
        db.session.commit()
    return redirect(url_for("profile", username=username))

@app.route("/unfollow/<username>", methods=["POST"])
@login_required
def unfollow(username):
    user = User.query.filter_by(username=username).first_or_404()
    if user != current_user:
        current_user.unfollow(user)  # Remove follow relationship
        db.session.commit()
    return redirect(url_for("profile", username=username))

@app.route("/like/<int:post_id>", methods=["POST"])
@login_required
def like(post_id):
    post = Post.query.get_or_404(post_id)
    # Toggle: if already liked to unlike, else like it
    if current_user.has_liked(post):
        current_user.unlike(post)
    else:
        current_user.like(post)
    db.session.commit()
    return redirect(request.referrer or url_for("index"))

@app.route("/comment/<int:post_id>", methods=["POST"])
@login_required
def add_comment(post_id):
    form = CommentForm()
    post = Post.query.get_or_404(post_id)
    if form.validate_on_submit():
        parent = form.parent_id.data or None  # Optional reply
        # Create new comment object (threaded logic handled by parent_id)
        comment = Comment(
            body=form.body.data,
            user=current_user,
            post=post,
            parent_id=int(parent) if parent else None
        )
        db.session.add(comment)
        db.session.commit()
        return redirect(request.referrer or url_for("index"))
    flash("Comment failed.")
    return redirect(url_for("index"))

@app.route("/share/<int:post_id>", methods=["POST"])
@login_required
def share_post(post_id):
    post = Post.query.get_or_404(post_id)
    post.share_count += 1
    db.session.commit()
    flash("Post shared.")
    return redirect(request.referrer or url_for("index"))

@app.route("/repost/<int:post_id>", methods=["POST"])
@login_required
def repost_post(post_id):
    post = Post.query.get_or_404(post_id)
    post.repost_count += 1  # Similar to share_count increment
    db.session.commit()
    flash("Post reposted.")
    return redirect(request.referrer or url_for("index"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:  # Already logged in
        return redirect(url_for("index"))
    form = LoginForm()
    if form.validate_on_submit():
        # Load user by username, then check password
        user = User.query.filter_by(username=form.username.data).first()
        if user is None or not user.check_password(form.password.data):
            flash("Invalid username or password")
            return redirect(url_for("login"))
        login_user(user, remember=form.remember_me.data)  # Start user session
        return redirect(url_for("index"))
    return render_template("login.html", form=form)

@app.route("/logout")
@login_required
def logout():
    logout_user()  # End login session
    return redirect(url_for("login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:  # Prevent registering while logged in
        return redirect(url_for("index"))
    form = RegistrationForm()
    if form.validate_on_submit():
        # Create new user and store hashed password
        user = User(username=form.username.data, email=form.email.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash("Registration complete! Please log in.")
        return redirect(url_for("login"))
    return render_template("register.html", form=form)

@app.route("/edit_profile", methods=["GET", "POST"])
@login_required
def edit_profile():
    form = HabitSelectionForm()
    ensure_default_habits()
    # Load all available habits for checkboxes
    form.habits.choices = [(h.id, h.name) for h in Habit.query.order_by(Habit.name).all()]
    if request.method == "GET":
        # Pre-fill habits the user is already tracking
        form.habits.data = [uh.habit_id for uh in current_user.user_habits]
    if form.validate_on_submit():
        # Remove old selections
        UserHabit.query.filter_by(user_id=current_user.id).delete()
        # Enforce 3-habit selection limit
        selected = form.habits.data[:3]
        for hid in selected:
            db.session.add(UserHabit(user_id=current_user.id, habit_id=hid))
        db.session.commit()
        flash("Habits updated.")
        return redirect(url_for("profile", username=current_user.username))
    return render_template("edit_profile.html", form=form)

@app.route("/followers/<username>")
@login_required
def followers_page(username):
    user = User.query.filter_by(username=username).first_or_404()
    followers = user.followers.all()  # All accounts following this user
    return render_template("followers_list.html", user=user, followers=followers)

@app.route("/following/<username>")
@login_required
def following_page(username):
    user = User.query.filter_by(username=username).first_or_404()
    following = user.followed.all()  # Accounts this user follows
    return render_template("following_list.html", user=user, following=following)

if __name__ == "__main__":
    app.run(debug=True)