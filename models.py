from peewee import *
from datetime import datetime

db = SqliteDatabase("news.db")

class BaseModel(Model):
    class Meta:
        database = db

class Channel(BaseModel):
    name = CharField(unique=True)
    url = CharField()
    last_checked = DateTimeField(null=True)

class Category(BaseModel):
    name = CharField(unique=True)
    skip_training = BooleanField(default=True)

class Post(BaseModel):
    channel = ForeignKeyField(Channel, backref='posts')
    text = TextField()
    views = IntegerField(default=0)
    date = DateTimeField(default=datetime.now)
    category = ForeignKeyField(Category, backref='posts', null=True)
    surrogate_key = CharField(unique=True)
    url = CharField(null=True)  # ссылка на пост

db.connect()
Post.drop_table(safe=True)
db.create_tables([Channel, Category, Post])

