from aiohttp import web
import aiohttp_jinja2
import jinja2
from models import Channel, Category, Post
from scraper import update_all_channels, MIN_TEXT_LENGTH
from ml import NewsClassifier
from datetime import datetime
from math import ceil
import asyncio



app = web.Application()
aiohttp_jinja2.setup(app, loader=jinja2.FileSystemLoader("templates"))
app.router.add_static('/static', 'static')


@aiohttp_jinja2.template("index.html")
async def index(request):
    params = request.query
    category_name = params.get("category")
    date_from = params.get("date_from")
    date_to = params.get("date_to")
    search_text = params.get("search", "").strip()
    page = int(params.get("page", 1))
    per_page = 20

    posts_query = Post.select().order_by(Post.date.desc())

    if category_name:
        posts_query = posts_query.join(Category).where(Category.name == category_name)
    if date_from:
        try:
            posts_query = posts_query.where(Post.date >= datetime.fromisoformat(date_from))
        except:
            pass
    if date_to:
        try:
            posts_query = posts_query.where(Post.date <= datetime.fromisoformat(date_to))
        except:
            pass
    if search_text:
        posts_query = posts_query.where(Post.text.contains(search_text))

    total_posts = posts_query.count()
    total_pages = ceil(total_posts / per_page)
    posts = posts_query.paginate(page, per_page)
    for post in posts:
        if isinstance(post.date, str):
            try:
                post.date = datetime.fromisoformat(post.date)
            except ValueError:
                post.date = None  # если дата некорректная

    return {
        "posts": posts,
        "categories": Category.select(),
        "request": request,
        "page": page,
        "total_pages": total_pages
    }


@aiohttp_jinja2.template("channels.html")
async def channels(request):
    return {"channels": Channel.select()}


async def add_channel(request):
    data = await request.post()
    Channel.create(name=data['name'], url=data['url'])
    raise web.HTTPFound("/channels")


async def delete_channel(request):
    data = await request.post()
    ch = Channel.get_by_id(data['id'])
    ch.delete_instance(recursive=True)
    raise web.HTTPFound("/channels")


@aiohttp_jinja2.template("categories.html")
async def categories(request):
    return {"categories": Category.select()}


async def add_category(request):
    data = await request.post()
    Category.create(name=data['name'])
    raise web.HTTPFound("/categories")

async def update_category(request):
    data = await request.post()
    cat = Category.get_by_id(data['id'])
    if 'name' in data:
        cat.name = data['name']
    if 'skip_training' in data:
        cat.skip_training = bool(int(data['skip_training']))
    cat.save()
    return web.Response(text="OK")


async def delete_category(request):
    data = await request.post()
    cat = Category.get_by_id(data['id'])
    cat.delete_instance(recursive=True)
    raise web.HTTPFound("/categories")


async def change_post_category(request):
    data = await request.post()
    post = Post.get_by_id(data['post_id'])
    category = Category.get_by_id(data['category_id'])
    post.category = category
    post.save()
    return web.Response(text="OK")


async def retrain_model(request):
    classifier = NewsClassifier()

    posts_for_training = [
        p for p in Post.select().where(Post.category.is_null(False))
        if not p.category.skip_training and p.text and len(p.text.strip()) >= MIN_TEXT_LENGTH
    ]

    texts = [p.text for p in posts_for_training]
    labels = [p.category.name for p in posts_for_training]

    if texts and labels:
        classifier.train(texts, labels)
        print("Модель переобучена и сохранена в news_model.pkl")

        # Обновляем только посты с категорией "Uncategorized" и достаточно длинным текстом
        for post in Post.select().where(Post.category.is_null(True) | (Post.category.name == "Uncategorized")):
            if not post.text or len(post.text.strip()) < MIN_TEXT_LENGTH:
                continue
            predicted_name = classifier.predict(post.text)
            category, _ = Category.get_or_create(name=predicted_name)
            if not category.skip_training:
                post.category = category
                post.save()
        print("Категории для новых/Uncategorized постов обновлены")

    raise web.HTTPFound("/")

app.add_routes([
    web.get("/", index),
    web.get("/channels", channels),
    web.post("/channels/add", add_channel),
    web.post("/channels/delete", delete_channel),
    web.get("/categories", categories),
    web.post("/categories/add", add_category),
    web.post("/categories/update", update_category),
    web.post("/categories/delete", delete_category),
    web.post("/posts/change_category", change_post_category),
    web.post("/ml/retrain", retrain_model),
])


async def background_task(app):
    while True:
        try:
            print("Обновление каналов...")
            await update_all_channels()
        except Exception as e:
            print("Ошибка фонового парсинга:", e)
        await asyncio.sleep(3600)


async def on_startup(app):
    app['bg_task'] = asyncio.create_task(background_task(app))


async def on_cleanup(app):
    app['bg_task'].cancel()
    try:
        await app['bg_task']
    except asyncio.CancelledError:
        pass


app.on_startup.append(on_startup)
app.on_cleanup.append(on_cleanup)

if __name__ == "__main__":
    web.run_app(app)
