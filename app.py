from flask import Flask, redirect, flash, render_template, url_for
import os
from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from typing import Optional
import sqlalchemy as sa
import sqlalchemy.orm as so

basedir = os.path.abspath(os.path.dirname(__file__))

#Class{
class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'you-will-never-guess'

class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember_me = BooleanField('Remember Me')
    submit = SubmitField('Sign In')

class User(db.Model):
      id: so.Mapped[int] = so.mapped_column(primary_key=True)
      username: so.Mapped[str] = so.mapped_column(sa.String(64), index=True, unique=True)
      email: so.Mapped[str] = so.mapped_column(sa.String(120), index=True, unique=True)
      password_hash: so.Mapped[Optional[str]] = so.mapped_column(sa.String(256))

      def __repr__(self):
        return '<User {}>'.format(self.username)
#}


app = Flask(__name__) # Initialize the Flask application
app.config['SECRET_KEY'] = 'you-will-never-guess'
db = SQLAlchemy(app) # Initialize the database
migrate = Migrate(app, db) # Initialize database migration support


#ROUTES{
@app.route('/') # Define the route for the home page
@app.route('/index') #@app.route is a decorator that binds a function to a URL
def index():
    user = {'username': 'Jose'} # Example User, in a real app this would come from the database
    posts = [
        {
            'author': {'username': 'John'},
            'body': 'Beautiful day in Portland!'
        },
        {
            'author': {'username': 'Susan'},
            'body': 'The Avengers movie was so cool!'
        },
        {
            'author': {'username': 'Jose'},
            'body': 'Flask is awesome!'
        }
    ]
    return render_template('index.html', title="Home Page", user=user, posts=posts) # Render the index.html template with user data

@app.route('/login', methods=['GET', 'POST'])
def login():
      form = LoginForm()
      if form.validate_on_submit():
           flash('Login requested for user {}, remember_me={}'.format(form.username.data, form.remember_me.data))
           return redirect(url_for('index'))
      return render_template('login.html', title='Sign In', form=form)
#}